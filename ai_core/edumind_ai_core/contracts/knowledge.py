"""Knowledge/evidence contracts separate reference validity from claim support."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt, PositiveInt
from edumind_ai_core.contracts.source import SourceSpan

Difficulty = Literal["easy", "medium", "hard", "unknown"]
ValidationStatus = Literal["valid", "needs_review", "invalid"]
UnitType = Literal["concept", "definition", "fact", "relation", "procedure"]


class ConceptRelationship(ContractModel):
    subject_concept_id: Identifier
    predicate: NonEmptyStr
    object_concept_id: Identifier
    evidence_ids: tuple[Identifier, ...] = ()


class Concept(ContractModel):
    concept_id: Identifier
    concept_name: NonEmptyStr
    normalized_name: NonEmptyStr
    aliases: tuple[NonEmptyStr, ...] = ()
    relationships: tuple[ConceptRelationship, ...] = ()
    validation_status: ValidationStatus = "valid"


class EvidenceReference(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    evidence_id: Identifier
    document_id: Identifier
    source_chunk_id: Identifier
    quote: Annotated[str, Field(strict=True, min_length=1)]
    page_from: PositiveInt
    page_to: PositiveInt
    chunk_start: NonNegativeInt
    chunk_end: NonNegativeInt
    source_spans: tuple[SourceSpan, ...] = ()
    reference_status: Literal["valid_reference", "invalid_reference"] = "valid_reference"
    relevance: Literal["relevant_evidence", "uncertain_evidence"] = "uncertain_evidence"
    claim_status: Literal["supported_claim", "unsupported_claim", "uncertain_claim"] = "uncertain_claim"
    support_method: Literal["exact_extractive", "independent_evaluator", "not_evaluated"] = "not_evaluated"

    @model_validator(mode="after")
    def valid_offsets(self) -> "EvidenceReference":
        if self.page_to < self.page_from or self.chunk_end <= self.chunk_start:
            raise ValueError("Evidence page/character offsets are reversed")
        if len(self.quote) != self.chunk_end - self.chunk_start:
            raise ValueError("Evidence quote length must match chunk offsets")
        if self.claim_status == "supported_claim" and self.support_method == "not_evaluated":
            raise ValueError("Claim support requires an identified assessment method")
        return self


class KnowledgeUnit(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    knowledge_unit_id: Identifier
    concept_id: Identifier
    concept_name: NonEmptyStr
    unit_type: UnitType
    content: NonEmptyStr
    topic: NonEmptyStr
    difficulty: Difficulty
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    source_chunk_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    document_id: Identifier
    extraction_model: NonEmptyStr
    prompt_version: NonEmptyStr
    validation_status: ValidationStatus
    mode: Literal["fixture_test", "real_model"] = "fixture_test"
    dataset_version: NonEmptyStr = "unspecified"
    pipeline_version: NonEmptyStr = "0.1.0"
    relation: ConceptRelationship | None = None
    steps: tuple[NonEmptyStr, ...] = ()
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def valid_details(self) -> "KnowledgeUnit":
        for refs in (self.evidence_ids, self.source_chunk_ids):
            if len(refs) != len(set(refs)):
                raise ValueError("Knowledge source references must be unique")
        if self.unit_type == "relation" and self.relation is None:
            raise ValueError("Relation units require structured relation details")
        if self.unit_type != "relation" and self.relation is not None:
            raise ValueError("Only relation units may carry relation details")
        if self.unit_type == "procedure" and not self.steps:
            raise ValueError("Procedure units require ordered steps")
        if self.unit_type != "procedure" and self.steps:
            raise ValueError("Only procedure units may carry steps")
        return self


class Definition(KnowledgeUnit):
    unit_type: Literal["definition"] = "definition"


class Fact(KnowledgeUnit):
    unit_type: Literal["fact"] = "fact"


class Relation(KnowledgeUnit):
    unit_type: Literal["relation"] = "relation"


class Procedure(KnowledgeUnit):
    unit_type: Literal["procedure"] = "procedure"


class EvidenceDraft(ContractModel):
    evidence_id: Identifier
    document_id: Identifier
    source_chunk_id: Identifier
    quote: Annotated[str, Field(
        strict=True,
        min_length=1,
        description="Exact verbatim substring copied from the identified source chunk.",
    )]
    chunk_start: NonNegativeInt
    chunk_end: NonNegativeInt


class KnowledgeDraft(ContractModel):
    """The provider must supply factual fields; application adds verified lineage."""

    knowledge_unit_id: Identifier
    concept_name: Annotated[NonEmptyStr, Field(
        description="Concise source concept explicitly named in the evidence quote.",
    )]
    unit_type: UnitType
    content: Annotated[NonEmptyStr, Field(
        description="One complete educational claim copied exactly from one evidence quote; never paraphrased.",
    )]
    topic: NonEmptyStr
    difficulty: Difficulty
    document_id: Identifier
    evidence: Annotated[tuple[EvidenceDraft, ...], Field(
        min_length=1,
        description="Source references that exactly support this unit; normally one quote for one claim.",
    )]
    relation: ConceptRelationship | None = None
    steps: tuple[NonEmptyStr, ...] = ()


class ExtractionPayload(ContractModel):
    units: Annotated[tuple[KnowledgeDraft, ...], Field(
        max_length=8,
        description="Up to eight distinct, source-grounded educational units covering the supplied chunks.",
    )]
