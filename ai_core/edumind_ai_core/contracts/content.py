"""Learning artifacts remain candidates until a separate Quality Gate decision."""

import unicodedata
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr
from edumind_ai_core.contracts.knowledge import Difficulty

ArtifactType = Literal["summary", "flashcard", "mcq", "mindmap", "practice_question"]


class ArtifactLineage(ContractModel):
    model: NonEmptyStr
    prompt_version: NonEmptyStr
    dataset_version: NonEmptyStr
    pipeline_version: NonEmptyStr
    created_at: AwareDatetime
    mode: Literal["fixture_test", "real_model"]


class SummaryContent(ContractModel):
    kind: Literal["summary"]
    title: NonEmptyStr
    topic: NonEmptyStr
    summary_text: NonEmptyStr
    key_points: Annotated[tuple[NonEmptyStr, ...], Field(min_length=1)]
    concept_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class FlashcardContent(ContractModel):
    kind: Literal["flashcard"]
    flashcard_id: Identifier
    front: NonEmptyStr
    back: NonEmptyStr
    concept_id: Identifier
    difficulty: Difficulty
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class MCQOption(ContractModel):
    option_id: Identifier
    text: NonEmptyStr


class MCQContent(ContractModel):
    kind: Literal["mcq"]
    question_id: Identifier
    question_text: Annotated[NonEmptyStr, Field(
        description="One unambiguous question in the source language that does not reveal the correct option.",
    )]
    options: Annotated[tuple[MCQOption, ...], Field(
        min_length=2,
        max_length=8,
        description="Prefer exactly four parallel, similarly scoped options with one source-supported answer.",
    )]
    correct_option_id: Identifier
    explanation: Annotated[NonEmptyStr, Field(
        description="Exact source-grounded explanation copied from validated knowledge or evidence.",
    )]
    concept_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    difficulty: Difficulty
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def one_correct_unique_options(self) -> "MCQContent":
        ids = [option.option_id for option in self.options]
        texts = [" ".join(unicodedata.normalize("NFC", option.text).casefold().split()) for option in self.options]
        if len(ids) != len(set(ids)) or len(texts) != len(set(texts)):
            raise ValueError("MCQ option IDs and normalized texts must be unique")
        if ids.count(self.correct_option_id) != 1:
            raise ValueError("MCQ must have exactly one referenced correct option")
        return self


class MindmapNode(ContractModel):
    node_id: Identifier
    label: NonEmptyStr
    concept_id: Identifier
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class MindmapEdge(ContractModel):
    source: Identifier
    target: Identifier
    label: NonEmptyStr
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class MindmapContent(ContractModel):
    kind: Literal["mindmap"]
    nodes: Annotated[tuple[MindmapNode, ...], Field(min_length=1)]
    edges: tuple[MindmapEdge, ...]

    @model_validator(mode="after")
    def valid_graph(self) -> "MindmapContent":
        ids = [node.node_id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("Mindmap node IDs must be unique")
        edge_keys = [(edge.source, edge.target, edge.label) for edge in self.edges]
        if len(edge_keys) != len(set(edge_keys)):
            raise ValueError("Mindmap edges must be unique")
        for edge in self.edges:
            if edge.source not in ids or edge.target not in ids:
                raise ValueError("Mindmap edge points to a missing node")
        return self


class PracticeQuestionContent(ContractModel):
    kind: Literal["practice_question"]
    question_id: Identifier
    question_text: NonEmptyStr
    reference_answer: NonEmptyStr
    concept_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    difficulty: Difficulty
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


ContentPayload = Annotated[SummaryContent | FlashcardContent | MCQContent | MindmapContent | PracticeQuestionContent, Field(discriminator="kind")]


class LearningContentCandidate(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    artifact_id: Identifier
    artifact_type: ArtifactType
    payload: ContentPayload
    concept_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    knowledge_unit_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    lineage: ArtifactLineage
    status: Literal["candidate"] = "candidate"

    @model_validator(mode="after")
    def validate_lineage_references(self) -> "LearningContentCandidate":
        if self.payload.kind != self.artifact_type:
            raise ValueError("Artifact type and payload discriminator must agree")
        for refs in (self.concept_ids, self.knowledge_unit_ids, self.evidence_ids):
            if len(refs) != len(set(refs)):
                raise ValueError("Candidate references must be unique")
        if isinstance(self.payload, MindmapContent):
            concepts = {node.concept_id for node in self.payload.nodes}
            evidence = {ref for node in self.payload.nodes for ref in node.evidence_ids} | {ref for edge in self.payload.edges for ref in edge.evidence_ids}
        elif isinstance(self.payload, FlashcardContent):
            concepts = {self.payload.concept_id}
            evidence = set(self.payload.evidence_ids)
        else:
            concepts = set(self.payload.concept_ids)
            evidence = set(self.payload.evidence_ids)
        if concepts != set(self.concept_ids):
            raise ValueError("Payload and candidate concept IDs must agree")
        if evidence != set(self.evidence_ids):
            raise ValueError("Payload and candidate evidence IDs must agree")
        return self


class GenerationPayload(ContractModel):
    artifact_id: Identifier
    artifact_type: ArtifactType
    payload: ContentPayload
    concept_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    knowledge_unit_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
