"""Stage 3: Postgres FTS + pgvector SQL-side owner ACL adapters for HybridRetriever.

Adapters are not exposed as a public v2 generation endpoint yet. Do not use the
v1 vector store without its new `owner_id` filter to serve multi-user v2.
"""
from __future__ import annotations

from collections.abc import Sequence

from app.db.storage_types import searchable_text
from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.db.models import Document, SourceChunk
from app.services.retrieval_pg import PGVectorStore, chunk_from_db
from edumind_ai_core.contracts.retrieval import RetrievalHit, EmbeddingMetadata


def authorized_scope(db: Session, owner_id: str, document_ids: Sequence[str]) -> tuple[str, ...]:
    if not owner_id or isinstance(document_ids, (str, bytes)) or not document_ids:
        raise ValueError("Explicit owner and document scope required")
    ids = tuple(sorted(set(document_ids)))
    if any(not isinstance(item, str) or not item.strip() for item in ids) or len(ids) > 20:
        raise ValueError("Invalid document scope")
    # SQL scope, not a Python filter over results obtained from other users.
    permitted = set(db.scalars(select(Document.id).where(Document.id.in_(ids),
                             Document.owner_id == owner_id)).all())
    if permitted != set(ids):
        raise PermissionError("Unauthorized document scope")
    return ids


class PGScopedLexicalSearcher:
    lexical_revision = "pg-fts-simple-v2-1"

    def __init__(self, db: Session, *, owner_id: str, metadata: EmbeddingMetadata,
                 source_revision: str | None = None, source_chunk_ids: Sequence[str] | None = None):
        self.db, self.owner_id, self.metadata = db, owner_id, metadata
        self.source_revision, self.source_chunk_ids = source_revision, source_chunk_ids

    def _statement(self, query: str, ids: Sequence[str], limit: int):
        config = literal_column("'simple'::regconfig")  # constant matches indexed expression
        vector = func.to_tsvector(config, func.coalesce(searchable_text(SourceChunk.text), ''))
        tsquery = func.plainto_tsquery(config, query)
        score = func.ts_rank_cd(vector, tsquery)
        return (select(SourceChunk, score.label('fts_score'))
                .join(Document, Document.id == SourceChunk.document_id)
                .where(Document.owner_id == self.owner_id, Document.id.in_(ids),
                       *([Document.sha256 == self.source_revision] if self.source_revision is not None else []),
                       *([SourceChunk.id.in_(self.source_chunk_ids)] if self.source_chunk_ids is not None else []),
                       vector.op('@@')(tsquery))
                .order_by(score.desc(), SourceChunk.id.asc()).limit(limit))

    def search(self, query: str, *, authorized_document_ids: Sequence[str], limit: int) -> tuple[RetrievalHit, ...]:
        if not query.strip() or not 1 <= limit <= 20:
            raise ValueError("Bad lexical retrieval query")
        ids = authorized_scope(self.db, self.owner_id, authorized_document_ids)
        if self.db.get_bind().dialect.name != "postgresql":
            raise RuntimeError("FTS preview requires PostgreSQL; no fixture fallback")
        rows = self.db.execute(self._statement(query, ids, limit)).all()
        return tuple(RetrievalHit(chunk=chunk_from_db(chunk),
                    similarity_score=float(score), retrieval_rank=i,
                    embedding_metadata=self.metadata)
                    for i, (chunk, score) in enumerate(rows, 1))


class PGScopedDenseSearcher:
    def __init__(self, db: Session, *, owner_id: str, embedding,
                 source_revision: str | None = None, source_chunk_ids: Sequence[str] | None = None):
        self.db, self.owner_id, self.embedding = db, owner_id, embedding
        self.source_revision, self.source_chunk_ids = source_revision, source_chunk_ids
        self.metadata = embedding.get_model_metadata()
        self.embedding_revision = self.metadata.model_revision
        self.store = PGVectorStore(db, self.metadata)

    def search(self, query: str, *, authorized_document_ids: Sequence[str], limit: int) -> tuple[RetrievalHit, ...]:
        if not query.strip() or not 1 <= limit <= 20:
            raise ValueError("Bad dense retrieval query")
        ids = authorized_scope(self.db, self.owner_id, authorized_document_ids)
        if self.db.get_bind().dialect.name != "postgresql":
            raise RuntimeError("Vector preview requires PostgreSQL; no fixture fallback")
        return self.store.search_similar(self.embedding.embed_query(query), self.metadata,
            top_k=limit, document_ids=ids, owner_id=self.owner_id,
            source_revision=self.source_revision, source_chunk_ids=self.source_chunk_ids)
