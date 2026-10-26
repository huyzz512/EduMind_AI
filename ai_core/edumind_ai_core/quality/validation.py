"""Independent structural and source-reference hard gates."""

from typing import Sequence
import unicodedata

from pydantic import ValidationError

from edumind_ai_core.contracts.content import LearningContentCandidate, MCQContent, MindmapContent
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.knowledge import EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


class SchemaValidator:
    def validate(self, candidate: object) -> tuple[LearningContentCandidate | None, tuple[str, ...]]:
        raw = candidate.model_dump(mode="json") if isinstance(candidate, LearningContentCandidate) else candidate
        try:
            return LearningContentCandidate.model_validate(raw), ()
        except (ValidationError, TypeError, ValueError):
            return None, ("invalid_candidate_schema",)


class EvidenceValidator:
    def validate(
        self, candidate: LearningContentCandidate, knowledge_units: Sequence[KnowledgeUnit],
        evidence: Sequence[EvidenceReference], chunks: Sequence[SourceChunk],
    ) -> tuple[tuple[EvidenceReference, ...], tuple[KnowledgeUnit, ...], tuple[str, ...], tuple[str, ...]]:
        failures, warnings = [], []
        refs = {ref.evidence_id: ref for ref in evidence}
        units = {unit.knowledge_unit_id: unit for unit in knowledge_units}
        if len(refs) != len(evidence) or len(units) != len(knowledge_units) or len({c.chunk_id for c in chunks}) != len(chunks):
            return (), (), ("ambiguous_evaluation_context_ids",), ()
        selected_units = []
        for key in candidate.knowledge_unit_ids:
            unit = units.get(key)
            if unit is None:
                failures.append("unknown_knowledge_unit")
                continue
            selected_units.append(unit)
            if unit.validation_status == "invalid":
                failures.append("invalid_knowledge_unit")
            elif unit.validation_status != "valid":
                warnings.append("knowledge_unit_needs_review")
            if unit.dataset_version != candidate.lineage.dataset_version or unit.pipeline_version != candidate.lineage.pipeline_version:
                failures.append("candidate_knowledge_lineage_mismatch")
            # Matching source references are independently checked again below.
            if not set(unit.evidence_ids).intersection(candidate.evidence_ids):
                failures.append("knowledge_unit_evidence_missing")
        if set(candidate.concept_ids) != {unit.concept_id for unit in selected_units}:
            failures.append("candidate_knowledge_concept_mismatch")
        selected_refs = []
        for key in candidate.evidence_ids:
            reference = refs.get(key)
            if reference is None:
                failures.append("unknown_evidence_id")
                continue
            related_units = [unit for unit in selected_units if key in unit.evidence_ids]
            if not related_units:
                failures.append("candidate_evidence_not_linked_to_knowledge")
                continue
            if any(reference.document_id != unit.document_id or reference.source_chunk_id not in unit.source_chunk_ids
                   for unit in related_units):
                failures.append("evidence_knowledge_source_mismatch")
                continue
            try:
                EvidenceReferenceValidator().validate(reference, chunks)
            except AICoreError as exc:
                failures.append(exc.error.code)
                continue
            selected_refs.append(reference)
        if isinstance(candidate.payload, MindmapContent):
            nodes = {node.node_id: node for node in candidate.payload.nodes}
            for node in candidate.payload.nodes:
                concept_units = [unit for unit in selected_units if unit.concept_id == node.concept_id]
                if not concept_units:
                    failures.append("mindmap_node_concept_mismatch")
                    continue
                labels = {
                    _normalized(value)
                    for unit in concept_units
                    for value in (unit.concept_name, unit.content)
                }
                if _normalized(node.label) not in labels:
                    failures.append("mindmap_node_concept_mismatch")
                grounded_ids = {key for unit in concept_units for key in unit.evidence_ids}
                if not set(node.evidence_ids).issubset(grounded_ids):
                    failures.append("mindmap_node_evidence_mismatch")
            for edge in candidate.payload.edges:
                source = nodes[edge.source]
                target = nodes[edge.target]
                related = []
                for unit in selected_units:
                    relation = unit.relation
                    if unit.unit_type != "relation" or relation is None:
                        continue
                    if (
                        relation.subject_concept_id == source.concept_id
                        and relation.object_concept_id == target.concept_id
                        and _normalized(relation.predicate) == _normalized(edge.label)
                    ):
                        related.append(unit)
                if not related:
                    failures.append("mindmap_edge_relation_not_grounded")
                    continue
                grounded_ids = set()
                for unit in related:
                    relation_ids = set(unit.relation.evidence_ids) if unit.relation else set()
                    grounded_ids.update(set(unit.evidence_ids).intersection(relation_ids) if relation_ids else unit.evidence_ids)
                if not set(edge.evidence_ids).issubset(grounded_ids):
                    failures.append("mindmap_edge_relation_not_grounded")
            if not candidate.payload.edges:
                warnings.append("mindmap_no_sourced_relations")
        elif isinstance(candidate.payload, MCQContent):
            correct = next(option for option in candidate.payload.options if option.option_id == candidate.payload.correct_option_id)
            if _normalized(correct.text) in _normalized(candidate.payload.question_text):
                failures.append("mcq_answer_revealed_in_question")
        return tuple(selected_refs), tuple(selected_units), tuple(dict.fromkeys(failures)), tuple(dict.fromkeys(warnings))
