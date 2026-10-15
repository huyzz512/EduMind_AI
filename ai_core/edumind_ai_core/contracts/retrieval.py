"""Dense embedding identities and source-preserving retrieval contracts."""

from typing import Annotated, Literal

from pydantic import Field, StrictBool, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, PositiveInt
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.contracts.knowledge import EvidenceReference
from edumind_ai_core.chunking.tokenizer import count_tokens

FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class EmbeddingMetadata(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    model_id: NonEmptyStr
    model_revision: NonEmptyStr
    dimension: PositiveInt
    normalized: StrictBool
    metric: Literal["cosine", "dot"] = "cosine"
    mode: Literal["fixture_test", "real_model"]
    model_fingerprint: NonEmptyStr | None = None


class VectorRecord(ContractModel):
    chunk: SourceChunk
    concept_ids: tuple[Identifier, ...] = ()
    evidence_ids: tuple[Identifier, ...] = ()

    @property
    def chunk_id(self) -> str:
        return self.chunk.chunk_id

    @property
    def document_id(self) -> str:
        return self.chunk.document_id


class RetrievalHit(ContractModel):
    chunk: SourceChunk
    similarity_score: FiniteFloat
    retrieval_rank: PositiveInt
    concept_ids: tuple[Identifier, ...] = ()
    evidence_ids: tuple[Identifier, ...] = ()
    embedding_metadata: EmbeddingMetadata

    @property
    def chunk_id(self) -> str:
        return self.chunk.chunk_id

    @property
    def document_id(self) -> str:
        return self.chunk.document_id

    @property
    def text(self) -> str:
        return self.chunk.text

    @property
    def page_from(self) -> int:
        return self.chunk.page_from

    @property
    def page_to(self) -> int:
        return self.chunk.page_to


class RetrievalResult(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    query_id: Identifier
    query: NonEmptyStr
    status: Literal["ready", "insufficient_context"]
    results: tuple[RetrievalHit, ...] = ()
    embedding_metadata: EmbeddingMetadata
    latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def check_results(self) -> "RetrievalResult":
        if (self.status == "ready") != bool(self.results):
            raise ValueError("Retrieval status must agree with its hits")
        if [hit.retrieval_rank for hit in self.results] != list(range(1, len(self.results) + 1)):
            raise ValueError("Retrieval ranks must be consecutive")
        if any(hit.embedding_metadata != self.embedding_metadata for hit in self.results):
            raise ValueError("Result embedding metadata mismatch")
        ids = [hit.chunk_id for hit in self.results]
        if len(ids) != len(set(ids)):
            raise ValueError("Retrieval chunk IDs must be unique")
        return self


class VectorIndexSnapshot(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    metadata: EmbeddingMetadata
    records: tuple[VectorRecord, ...]
    vectors: tuple[tuple[FiniteFloat, ...], ...]

    @model_validator(mode="after")
    def check_shape(self) -> "VectorIndexSnapshot":
        if len(self.records) != len(self.vectors):
            raise ValueError("Snapshot vector and record counts differ")
        if any(len(vector) != self.metadata.dimension for vector in self.vectors):
            raise ValueError("Snapshot vector dimension mismatch")
        ids = [record.chunk_id for record in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("Snapshot chunk IDs must be unique")
        return self


class RAGContext(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    query_id: Identifier
    query: NonEmptyStr
    status: Literal["ready", "insufficient_context"]
    passages: tuple[RetrievalHit, ...] = ()
    evidence_references: tuple[EvidenceReference, ...] = ()
    token_count: Annotated[int, Field(strict=True, ge=0)]
    tokenizer_version: Literal["whitespace-v1"] = "whitespace-v1"
    embedding_metadata: EmbeddingMetadata
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def check_context(self) -> "RAGContext":
        if (self.status == "ready") != bool(self.passages):
            raise ValueError("RAG context status must agree with passages")
        if self.token_count != sum(count_tokens(hit.text) for hit in self.passages):
            raise ValueError("RAG context token count must match passage text")
        chunks = {hit.chunk_id: hit.chunk for hit in self.passages}
        if len(chunks) != len(self.passages):
            raise ValueError("RAG passages must have unique chunk IDs")
        evidence_ids = [ref.evidence_id for ref in self.evidence_references]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("RAG evidence IDs must be unique")
        for reference in self.evidence_references:
            chunk = chunks.get(reference.source_chunk_id)
            if chunk is None or chunk.document_id != reference.document_id:
                raise ValueError("RAG evidence must belong to a context passage")
            if chunk.text[reference.chunk_start:reference.chunk_end] != reference.quote:
                raise ValueError("RAG evidence quotes must match context source")
        return self
