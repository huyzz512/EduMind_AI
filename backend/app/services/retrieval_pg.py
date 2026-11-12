"""PostgreSQL pgvector adapter for Huy's VectorStoreProtocol.

The vectors remain *real BGE* only when EMBEDDING_MODE=real_model with local pinned weights.
For fixture_test the generated token-hash vectors are solely integration test data.
"""
from hashlib import sha256
import json
from typing import Sequence

import numpy as np
from sqlalchemy import Float, String, bindparam, cast, select, text
from sqlalchemy.orm import Session

from edumind_ai_core.contracts.retrieval import (
    EmbeddingMetadata, RetrievalHit, VectorRecord,
)
from edumind_ai_core.contracts.source import SourceChunk as AISourceChunk
from edumind_ai_core.embeddings.service import validate_vectors

from app.db.models import Document, SourceChunk
from app.db.models.chunk_embedding import ChunkEmbedding, Vector1024


def metadata_key(metadata: EmbeddingMetadata) -> str:
    """Include revision/mode/model fingerprint so indexes cannot silently mix."""
    payload = json.dumps(metadata.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def chunk_from_db(row: SourceChunk) -> AISourceChunk:
    """Reconstruct the AI Core contract, preserving page, source spans and chunk ID."""
    return AISourceChunk(
        chunk_id=row.id, document_id=row.document_id, text=row.text,
        heading=row.heading, section=row.section,
        page_from=row.page_from, page_to=row.page_to,
        source_block_ids=tuple(row.source_block_ids),
        source_spans=tuple(row.source_spans),
        chunk_index=row.chunk_index, token_count=row.token_count,
        dataset_version=row.dataset_version,
        pipeline_version=row.pipeline_version,
        parser_version=row.parser_version,
        chunker_version=row.chunker_version,
        tokenizer_version=row.tokenizer_version,
        content_sha256=row.content_sha256,
    )


class PGVectorStore:
    """DB-backed store. Caller must enforce owner_id before calling it.

    Exact pgvector cosine search for PostgreSQL. In-memory SQLite similarity is
    permitted *only* with test_mode=True to exercise the service without DB access.
    """

    def __init__(self, db: Session, metadata: EmbeddingMetadata, *, test_mode: bool = False):
        self.db = db
        self.metadata = EmbeddingMetadata.model_validate(metadata)
        self.index_key = metadata_key(self.metadata)
        self.test_mode = test_mode
        if self.metadata.dimension != 1024 or self.metadata.metric != "cosine":
            raise ValueError("Step 7 index requires cosine embeddings with 1024 dimensions")

    def _verify_metadata(self, metadata: EmbeddingMetadata):
        if metadata != self.metadata:
            raise ValueError("Embedding model/revision/mode/normalization mismatch")

    def count_existing(self, chunk_ids: Sequence[str]) -> int:
        if not chunk_ids:
            return 0
        return len(self.db.scalars(select(ChunkEmbedding.chunk_id).where(
            ChunkEmbedding.chunk_id.in_(chunk_ids), ChunkEmbedding.index_key == self.index_key
        )).all())

    def add_embeddings(self, records: Sequence[VectorRecord], vectors: np.ndarray,
                       metadata: EmbeddingMetadata) -> None:
        self._verify_metadata(metadata)
        array = validate_vectors(vectors, len(records), metadata)
        keys = [record.chunk_id for record in records]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate chunk IDs")
        if self.count_existing(keys):
            raise ValueError("One or more chunks already indexed with this model identity")
        for record, vector in zip(records, array):
            if self.db.get(SourceChunk, record.chunk_id) is None:
                raise ValueError("Source chunk is missing from database")
            if self.db.get_bind().dialect.name == "postgresql":
                # Explicit casts avoid relying on a machine-wide psycopg vector adapter.
                # Values are bound, not interpolated into SQL, to avoid injection.
                self.db.execute(text("""
                    INSERT INTO chunk_embeddings
                        (chunk_id, index_key, metadata_json, embedding)
                    VALUES
                        (:chunk_id, :index_key,
                         CAST(:metadata_json AS jsonb), CAST(:vector_text AS vector(1024)))
                """), {
                    "chunk_id": record.chunk_id,
                    "index_key": self.index_key,
                    "metadata_json": json.dumps(metadata.model_dump(mode="json")),
                    "vector_text": "[" + ",".join(format(float(v), ".12g") for v in vector) + "]",
                })
            else:
                # JSON variant exists ONLY in isolated SQLite tests.
                self.db.add(ChunkEmbedding(
                    chunk_id=record.chunk_id, index_key=self.index_key,
                    metadata_json=metadata.model_dump(mode="json"),
                    embedding=[float(v) for v in vector],
                ))
        # The API transaction commits once after all entries are added.

    def search_similar(
        self, query_vector: np.ndarray, metadata: EmbeddingMetadata, *, top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        concept_ids: Sequence[str] | None = None,
        min_similarity: float | None = None,
        owner_id: str | None = None,
        source_revision: str | None = None,
        source_chunk_ids: Sequence[str] | None = None,
    ) -> tuple[RetrievalHit, ...]:
        self._verify_metadata(metadata)
        if type(top_k) is not int or not 1 <= top_k <= 20:
            raise ValueError("top_k must be 1..20")
        # No unrestricted scanning across other people's private documents.
        if document_ids is None or isinstance(document_ids, (str, bytes)):
            raise ValueError("Authorized document_ids must be provided explicitly")
        ids = list(document_ids)
        if not ids:
            return ()
        if any(not isinstance(x, str) or not x.strip() for x in ids):
            raise ValueError("Invalid document ID")
        if concept_ids is not None:
            # No persisted concept mapping exists yet; silently ignoring is unsafe.
            raise ValueError("Concept filtering is not implemented in Step 7")
        if min_similarity is not None and not (-1 <= min_similarity <= 1):
            raise ValueError("min_similarity must be within [-1,1]")
        query = validate_vectors(np.asarray(query_vector).reshape(1, -1), 1, metadata)[0]
        revision_scope = ([Document.sha256 == source_revision] if source_revision is not None else [])
        chunk_scope = ([SourceChunk.id.in_(source_chunk_ids)] if source_chunk_ids is not None else [])

        # Metadata identity is scoped by index_key, and document ownership has
        # already been checked by the API; this query repeats the document filter.
        if self.db.get_bind().dialect.name == "postgresql":
            vector_str = "[" + ",".join(format(float(x), ".12g") for x in query) + "]"
            # Explicit CAST is needed because DB driver binds a string parameter.
            distance = ChunkEmbedding.embedding.op("<=>", return_type=Float)(
                cast(bindparam("search_vector", type_=String), Vector1024())
            )
            stmt = (select(SourceChunk, (1.0 - distance).label("score"))
                    .join(ChunkEmbedding, ChunkEmbedding.chunk_id == SourceChunk.id)
                    .join(Document, Document.id == SourceChunk.document_id)
                    .where(ChunkEmbedding.index_key == self.index_key,
                           SourceChunk.document_id.in_(ids),
                           Document.id.in_(ids),
                           *revision_scope, *chunk_scope,
                           *([Document.owner_id == owner_id] if owner_id is not None else []))
                    .order_by(distance.asc(), SourceChunk.id.asc())
                    .limit(top_k))
            ranked = [(row, float(score)) for row, score in self.db.execute(stmt, {"search_vector": vector_str})]
        elif self.db.get_bind().dialect.name == "sqlite" and self.test_mode:
            # Explicit test-only exact calculation; NOT a pgvector benchmark.
            stmt = (select(SourceChunk, ChunkEmbedding.embedding)
                    .join(ChunkEmbedding, ChunkEmbedding.chunk_id == SourceChunk.id)
                    .join(Document, Document.id == SourceChunk.document_id)
                    .where(ChunkEmbedding.index_key == self.index_key,
                           SourceChunk.document_id.in_(ids),
                           *revision_scope, *chunk_scope,
                           *([Document.owner_id == owner_id] if owner_id is not None else [])))
            scored = []
            for row, vector in self.db.execute(stmt):
                stored = np.asarray(vector, dtype=np.float64)
                score = float(np.dot(stored, query) / np.linalg.norm(stored) / np.linalg.norm(query))
                scored.append((row, score))
            ranked = sorted(scored, key=lambda x: (-x[1], x[0].id))[:top_k]
        else:
            raise RuntimeError("pgvector search requires PostgreSQL")
        if min_similarity is not None:
            ranked = [(row, score) for row, score in ranked if score >= min_similarity]
        return tuple(RetrievalHit(
            chunk=chunk_from_db(row), similarity_score=score,
            retrieval_rank=rank, embedding_metadata=self.metadata,
        ) for rank, (row, score) in enumerate(ranked, 1))

    def delete_embeddings(self, chunk_ids: Sequence[str]) -> int:
        raise RuntimeError("Deleting vector versions requires an explicit admin workflow")
