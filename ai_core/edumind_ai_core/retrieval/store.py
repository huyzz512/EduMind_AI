"""Small exact NumPy vector store with validated, non-executable JSON snapshots."""

from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable
import math

import numpy as np

from edumind_ai_core.contracts.retrieval import (
    EmbeddingMetadata, RetrievalHit, VectorIndexSnapshot, VectorRecord,
)
from edumind_ai_core.embeddings.service import validate_vectors


@runtime_checkable
class VectorStoreProtocol(Protocol):
    metadata: EmbeddingMetadata

    def add_embeddings(
        self, records: Sequence[VectorRecord], vectors: np.ndarray,
        metadata: EmbeddingMetadata,
    ) -> None: ...

    def search_similar(
        self, query_vector: np.ndarray, metadata: EmbeddingMetadata,
        *, top_k: int = 5, document_ids: Sequence[str] | None = None,
        concept_ids: Sequence[str] | None = None, min_similarity: float | None = None,
    ) -> tuple[RetrievalHit, ...]: ...

    def delete_embeddings(self, chunk_ids: Sequence[str]) -> int: ...


def _filter_values(values: Sequence[str] | None) -> set[str] | None:
    if values is None:
        return None
    if isinstance(values, (str, bytes)) or any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError("Filters must be sequences of nonempty IDs")
    return set(values)


class LocalVectorStore:
    """Exact dense search for offline development, not a production database.

    Document filters are an intersection with caller-authorized document IDs.
    None means no filter; an explicit empty filter means no eligible records.
    Ties sort by stable chunk ID. Adds are atomic and refuse duplicate IDs.
    """

    def __init__(self, metadata: EmbeddingMetadata):
        self.metadata = EmbeddingMetadata.model_validate(metadata)
        self._records: dict[str, VectorRecord] = {}
        self._vectors: dict[str, np.ndarray] = {}

    def __len__(self) -> int:
        return len(self._records)

    def _check_metadata(self, metadata: EmbeddingMetadata) -> None:
        if metadata != self.metadata:
            raise ValueError("Embedding model/revision/dimension/normalization/metric mismatch")

    def add_embeddings(
        self, records: Sequence[VectorRecord], vectors: np.ndarray,
        metadata: EmbeddingMetadata,
    ) -> None:
        self._check_metadata(metadata)
        validated = [VectorRecord.model_validate(record) for record in records]
        array = validate_vectors(vectors, len(validated), metadata)
        ids = [record.chunk_id for record in validated]
        if len(ids) != len(set(ids)) or any(key in self._records for key in ids):
            raise ValueError("Chunk IDs already indexed; delete explicitly before replacing")
        for record, vector in zip(validated, array):
            self._records[record.chunk_id] = record
            self._vectors[record.chunk_id] = vector

    def filter_by_document(self, document_ids: Sequence[str]) -> tuple[VectorRecord, ...]:
        allowed = _filter_values(document_ids)
        return tuple(record for key, record in sorted(self._records.items()) if record.document_id in allowed)

    def filter_by_concept(self, concept_ids: Sequence[str]) -> tuple[VectorRecord, ...]:
        concepts = _filter_values(concept_ids)
        return tuple(record for key, record in sorted(self._records.items()) if concepts.intersection(record.concept_ids))

    def search_similar(
        self, query_vector: np.ndarray, metadata: EmbeddingMetadata,
        *, top_k: int = 5, document_ids: Sequence[str] | None = None,
        concept_ids: Sequence[str] | None = None, min_similarity: float | None = None,
    ) -> tuple[RetrievalHit, ...]:
        self._check_metadata(metadata)
        if type(top_k) is not int or top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if min_similarity is not None and (
            isinstance(min_similarity, bool) or not isinstance(min_similarity, (int, float))
            or not math.isfinite(min_similarity)
        ):
            raise ValueError("min_similarity must be finite")
        docs = _filter_values(document_ids)
        concepts = _filter_values(concept_ids)
        # Query validation still runs on empty indexes, catching incompatible callers.
        query = np.asarray(query_vector)
        if query.shape != (metadata.dimension,):
            raise ValueError("Query vector dimension mismatch")
        query = validate_vectors(query.reshape(1, -1), 1, metadata)[0]
        ids = sorted(
            key for key, record in self._records.items()
            if (docs is None or record.document_id in docs)
            and (concepts is None or concepts.intersection(record.concept_ids))
        )
        if not ids:
            return ()
        matrix = np.array([self._vectors[key] for key in ids])
        if metadata.metric == "cosine":
            scores = (matrix / np.linalg.norm(matrix, axis=1, keepdims=True)) @ (query / np.linalg.norm(query))
            scores = np.clip(scores, -1.0, 1.0)
        else:
            scores = matrix @ query
        if not np.isfinite(scores).all():
            raise ValueError("Similarity overflow; embeddings cannot be safely compared")
        ranked = sorted(zip(ids, scores), key=lambda pair: (-float(pair[1]), pair[0]))
        ranked = [pair for pair in ranked if min_similarity is None or pair[1] >= min_similarity][:top_k]
        return tuple(
            RetrievalHit(
                chunk=self._records[key].chunk, similarity_score=float(score), retrieval_rank=rank,
                concept_ids=self._records[key].concept_ids,
                evidence_ids=self._records[key].evidence_ids, embedding_metadata=metadata,
            )
            for rank, (key, score) in enumerate(ranked, 1)
        )

    def delete_embeddings(self, chunk_ids: Sequence[str]) -> int:
        keys = _filter_values(chunk_ids)
        deleted = 0
        for key in keys:
            if key in self._records:
                del self._records[key]
                del self._vectors[key]
                deleted += 1
        return deleted

    def save_index(self, path: str | Path, *, overwrite: bool = False) -> Path:
        destination = Path(path)
        keys = sorted(self._records)
        snapshot = VectorIndexSnapshot(
            metadata=self.metadata, records=tuple(self._records[key] for key in keys),
            vectors=tuple(tuple(float(v) for v in self._vectors[key]) for key in keys),
        )
        # Exclusive create is the default; no pickle or object NumPy payloads.
        with destination.open("w" if overwrite else "x", encoding="utf-8") as stream:
            stream.write(snapshot.model_dump_json(indent=2))
            stream.write("\n")
        return destination

    @classmethod
    def load_index(
        cls, path: str | Path, *, expected_metadata: EmbeddingMetadata,
    ) -> "LocalVectorStore":
        snapshot = VectorIndexSnapshot.model_validate_json(Path(path).read_text(encoding="utf-8"))
        if snapshot.metadata != expected_metadata:
            raise ValueError("Snapshot embedding identity differs from requested model metadata")
        store = cls(expected_metadata)
        vectors = np.array(snapshot.vectors, dtype=np.float64).reshape((-1, expected_metadata.dimension))
        store.add_embeddings(snapshot.records, vectors, snapshot.metadata)
        return store
