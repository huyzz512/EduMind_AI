"""Versioned, source-traceable AI-side contracts for the platform handoff."""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, SHA256
from edumind_ai_core.contracts.knowledge import EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.providers.base import ProviderMetadata
from edumind_ai_core.contracts.errors import AICoreError

V2 = Literal["2.0.0"]
ScopeKind = Literal["document", "chapter", "topic"]
ArtifactKind = Literal["summary", "flashcard", "mindmap", "mcq", "qa"]


class AIErrorV2(ContractModel):
    contract_version: V2 = "2.0.0"
    code: NonEmptyStr
    stage: NonEmptyStr
    retryable: bool
    safe_detail: NonEmptyStr


def error_from_exception(exc: AICoreError) -> AIErrorV2:
    """Backend serialization boundary; never includes raw provider response."""
    return AIErrorV2(code=exc.error.code, stage=exc.error.stage,
                     retryable=exc.error.retryable, safe_detail=exc.error.safe_detail)


class PreparationIdentity(ContractModel):
    contract_version: V2 = "2.0.0"
    pipeline_version: V2 = "2.0.0"
    document_id: Identifier
    document_hash: SHA256
    chunking_version: NonEmptyStr
    embedding_revision: NonEmptyStr
    extraction_model: NonEmptyStr
    extraction_prompt_version: NonEmptyStr

    @property
    def cache_key(self) -> str:
        fields = (self.contract_version, self.pipeline_version, self.document_id,
                  self.document_hash, self.chunking_version, self.embedding_revision,
                  self.extraction_model, self.extraction_prompt_version)
        return sha256("\x1f".join(fields).encode("utf-8")).hexdigest()


class PreparationInput(ContractModel):
    identity: PreparationIdentity
    chunks: tuple[SourceChunk, ...]
    allow_external_processing: bool
    authorized_document_ids: tuple[Identifier, ...]

    @model_validator(mode="after")
    def verify_scope(self) -> "PreparationInput":
        if not self.chunks or not self.authorized_document_ids:
            raise ValueError("Preparation needs chunks and an authorized scope")
        if self.identity.document_id not in self.authorized_document_ids:
            raise ValueError("Document is outside authorized scope")
        if any(c.document_id != self.identity.document_id for c in self.chunks):
            raise ValueError("Mixed document chunks")
        if len({c.chunk_id for c in self.chunks}) != len(self.chunks):
            raise ValueError("Duplicate chunk IDs")
        return self


class V2Evidence(ContractModel):
    contract_version: V2 = "2.0.0"
    reference: EvidenceReference
    quote_sha256: SHA256

    @model_validator(mode="after")
    def verify_hash(self) -> "V2Evidence":
        if sha256(self.reference.quote.encode("utf-8")).hexdigest() != self.quote_sha256:
            raise ValueError("Evidence quote hash mismatch")
        return self


class V2KnowledgeUnit(ContractModel):
    contract_version: V2 = "2.0.0"
    unit: KnowledgeUnit
    content_sha256: SHA256

    @model_validator(mode="after")
    def verify_hash(self) -> "V2KnowledgeUnit":
        if sha256(self.unit.content.encode("utf-8")).hexdigest() != self.content_sha256:
            raise ValueError("Knowledge content hash mismatch")
        if self.unit.validation_status != "valid":
            raise ValueError("Only validated units belong in prepared knowledge")
        return self


class PreparationOutput(ContractModel):
    identity: PreparationIdentity
    units: tuple[V2KnowledgeUnit, ...]
    evidence: tuple[V2Evidence, ...]
    provider_runs: tuple[ProviderMetadata, ...]
    status: Literal["ready", "insufficient_knowledge"]

    @model_validator(mode="after")
    def verify_lineage(self) -> "PreparationOutput":
        if (self.status == "ready") != bool(self.units):
            raise ValueError("Preparation status does not match units")
        refs = {e.reference.evidence_id: e.reference for e in self.evidence}
        if len(refs) != len(self.evidence):
            raise ValueError("Duplicate evidence IDs")
        if len({u.unit.knowledge_unit_id for u in self.units}) != len(self.units):
            raise ValueError("Duplicate knowledge IDs")
        for wrapped in self.units:
            unit = wrapped.unit
            if unit.document_id != self.identity.document_id or unit.pipeline_version != self.identity.pipeline_version:
                raise ValueError("Knowledge lineage mismatch")
            if unit.extraction_model != self.identity.extraction_model or unit.prompt_version != self.identity.extraction_prompt_version:
                raise ValueError("Extraction lineage mismatch")
            if not set(unit.evidence_ids).issubset(refs):
                raise ValueError("Knowledge has missing evidence")
            if set(unit.source_chunk_ids) != {refs[eid].source_chunk_id for eid in unit.evidence_ids}:
                raise ValueError("Knowledge/evidence chunk lineage mismatch")
            if unit.relation is not None and not set(unit.relation.evidence_ids).issubset(unit.evidence_ids):
                raise ValueError("Relation references evidence outside its knowledge unit")
        if any(ref.document_id != self.identity.document_id for ref in refs.values()):
            raise ValueError("Cross-document evidence")
        return self


class GenerationScope(ContractModel):
    kind: ScopeKind
    value: NonEmptyStr | None = None

    @model_validator(mode="after")
    def check_value(self) -> "GenerationScope":
        if (self.kind == "document") != (self.value is None):
            raise ValueError("Document scope has no value; chapter/topic scope needs one")
        return self


class GenerationInput(ContractModel):
    contract_version: V2 = "2.0.0"
    document_id: Identifier
    kind: ArtifactKind
    scope: GenerationScope
    query: NonEmptyStr
    language: NonEmptyStr = "vi"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    length: Literal["short", "medium", "detailed"] = "medium"
    count: Annotated[int, Field(strict=True, ge=1, le=20)] = 1
    allow_external_processing: bool

    @model_validator(mode="after")
    def check_count(self) -> "GenerationInput":
        if self.kind in {"summary", "mindmap", "qa"} and self.count != 1:
            raise ValueError("This artifact type produces one result")
        if self.kind == "mcq" and self.count > 10:
            raise ValueError("MCQ batch must contain at most ten questions")
        return self


class Claim(ContractModel):
    claim_id: Identifier
    text: NonEmptyStr
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_evidence(self) -> "Claim":
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Repeated evidence ID in claim")
        return self


class ChapterSummary(ContractModel):
    chapter: NonEmptyStr
    text: NonEmptyStr
    claim_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class SummaryPayload(ContractModel):
    kind: Literal["summary"] = "summary"
    title: NonEmptyStr
    outline: Annotated[tuple[NonEmptyStr, ...], Field(min_length=1)]
    chapters: Annotated[tuple[ChapterSummary, ...], Field(min_length=1)]
    display_content: NonEmptyStr


class FlashcardItem(ContractModel):
    item_id: Identifier
    objective: NonEmptyStr
    front: NonEmptyStr
    back: NonEmptyStr
    difficulty: Literal["easy", "medium", "hard"]
    claim_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class FlashcardPayload(ContractModel):
    kind: Literal["flashcard"] = "flashcard"
    items: Annotated[tuple[FlashcardItem, ...], Field(min_length=1, max_length=20)]


class MindmapNode(ContractModel):
    node_id: Identifier
    concept_id: Identifier
    label: NonEmptyStr
    claim_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class MindmapEdge(ContractModel):
    source: Identifier
    target: Identifier
    label: NonEmptyStr
    claim_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class MindmapPayload(ContractModel):
    kind: Literal["mindmap"] = "mindmap"
    nodes: Annotated[tuple[MindmapNode, ...], Field(min_length=1)]
    edges: Annotated[tuple[MindmapEdge, ...], Field(min_length=1)]


class MCQOption(ContractModel):
    option_id: Identifier
    text: NonEmptyStr


class MCQItem(ContractModel):
    item_id: Identifier
    blueprint_id: Identifier
    question: NonEmptyStr
    options: Annotated[tuple[MCQOption, ...], Field(min_length=4, max_length=4)]
    correct_option_id: Identifier
    explanation: NonEmptyStr
    difficulty: Literal["easy", "medium", "hard"]
    cognitive_level: Literal["remember", "understand", "apply"]
    claim_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def check_options(self) -> "MCQItem":
        ids = [o.option_id for o in self.options]
        texts = [" ".join(o.text.casefold().split()) for o in self.options]
        if len(set(ids)) != 4 or len(set(texts)) != 4 or self.correct_option_id not in ids:
            raise ValueError("MCQ requires four unique options and one correct ID")
        return self

    def student_view(self) -> dict:
        """Safe pre-submission contract; excludes answer, explanation and claim IDs."""
        return {"item_id": self.item_id, "question": self.question,
                "options": [o.model_dump() for o in self.options],
                "difficulty": self.difficulty}


class MCQPayload(ContractModel):
    kind: Literal["mcq"] = "mcq"
    items: Annotated[tuple[MCQItem, ...], Field(min_length=1, max_length=10)]


class QAPayload(ContractModel):
    kind: Literal["qa"] = "qa"
    answer: NonEmptyStr
    abstained: bool = False


Payload = Annotated[SummaryPayload | FlashcardPayload | MindmapPayload | MCQPayload | QAPayload,
                    Field(discriminator="kind")]


class Artifact(ContractModel):
    contract_version: V2 = "2.0.0"
    artifact_id: Identifier
    document_id: Identifier
    pipeline_version: V2 = "2.0.0"
    kind: ArtifactKind
    payload: Payload
    claims: tuple[Claim, ...]
    model: NonEmptyStr
    prompt_version: NonEmptyStr
    source_document_hash: SHA256

    @model_validator(mode="after")
    def check_claim_links(self) -> "Artifact":
        if self.kind != self.payload.kind:
            raise ValueError("Artifact kind and payload disagree")
        ids = [c.claim_id for c in self.claims]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate claim IDs")
        used: set[str] = set()
        if isinstance(self.payload, SummaryPayload):
            used = {cid for chapter in self.payload.chapters for cid in chapter.claim_ids}
        elif isinstance(self.payload, FlashcardPayload):
            used = {cid for item in self.payload.items for cid in item.claim_ids}
        elif isinstance(self.payload, MindmapPayload):
            used = {cid for item in (*self.payload.nodes, *self.payload.edges) for cid in item.claim_ids}
        elif isinstance(self.payload, MCQPayload):
            used = {cid for item in self.payload.items for cid in item.claim_ids}
        elif not self.payload.abstained:
            used = set(ids)
        if used != set(ids):
            raise ValueError("Every claim must be used and every claim link must exist")
        if isinstance(self.payload, QAPayload) and self.payload.abstained and self.claims:
            raise ValueError("Abstained QA cannot contain factual claims")
        return self


class QualityScores(ContractModel):
    grounding: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    correctness: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    coverage: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    clarity: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    pedagogy: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    relevance: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    diversity: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class ValidationResult(ContractModel):
    contract_version: V2 = "2.0.0"
    artifact_id: Identifier
    status: Literal["accepted", "needs_review", "rejected"]
    dqs: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] | None
    scores: QualityScores | None
    reason_codes: tuple[NonEmptyStr, ...] = ()
    revision_count: Annotated[int, Field(strict=True, ge=0, le=1)] = 0


class GenerationOutput(ContractModel):
    artifact: Artifact
    validation: ValidationResult
    provider_runs: tuple[ProviderMetadata, ...]

    @model_validator(mode="after")
    def check_identity(self) -> "GenerationOutput":
        if self.artifact.artifact_id != self.validation.artifact_id:
            raise ValueError("Validation belongs to another artifact")
        return self
