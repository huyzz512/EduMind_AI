"""Transparent scoring: exact weights, claim assessment and set coverage."""

from typing import Callable, Literal, Sequence
import re
import unicodedata

from edumind_ai_core.contracts.content import (
    FlashcardContent, LearningContentCandidate, MCQContent, MindmapContent,
    PracticeQuestionContent, SummaryContent,
)
from edumind_ai_core.contracts.knowledge import EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.quality import (
    ClaimAssessment, ComponentScores, CoverageResult, GroundingResult, WEIGHTS,
)

ClaimJudge = Callable[[str, Sequence[EvidenceReference]], Literal["supported", "unsupported", "uncertain"]]
ConsistencyJudge = Callable[[LearningContentCandidate, Sequence[KnowledgeUnit], Sequence[EvidenceReference]],
                            Literal["consistent", "contradiction", "uncertain"]]


def normalized_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def sentences(text: str) -> tuple[str, ...]:
    return tuple(piece.strip() for piece in re.split(r"(?<=[.!?])\s+|\n+", text) if piece.strip())


def factual_claims(
    candidate: LearningContentCandidate,
    knowledge_units: Sequence[KnowledgeUnit] = (),
) -> tuple[str, ...]:
    """Answer-content rubric; prompts/titles are pedagogical labels, not assessed."""
    payload = candidate.payload
    if isinstance(payload, SummaryContent):
        texts = (payload.summary_text, *payload.key_points)
    elif isinstance(payload, FlashcardContent):
        texts = (payload.back,)
    elif isinstance(payload, MCQContent):
        answer = next(option.text for option in payload.options if option.option_id == payload.correct_option_id)
        texts = (answer, payload.explanation)
    elif isinstance(payload, PracticeQuestionContent):
        texts = (payload.reference_answer,)
    elif isinstance(payload, MindmapContent):
        # Node/edge labels are compact graph labels, not necessarily complete factual
        # sentences. EvidenceValidator first binds them to exact concepts/relations;
        # score the immutable unit claims that those labels represent.
        nodes = {node.node_id: node for node in payload.nodes}
        texts_list = []
        for node in payload.nodes:
            units = [unit for unit in knowledge_units if unit.concept_id == node.concept_id]
            exact = next((unit.content for unit in units if normalized_text(node.label) in {
                normalized_text(unit.concept_name), normalized_text(unit.content),
            }), None)
            texts_list.append(exact or node.label)
        for edge in payload.edges:
            source, target = nodes[edge.source], nodes[edge.target]
            exact = next((unit.content for unit in knowledge_units
                if unit.unit_type == "relation" and unit.relation is not None
                and unit.relation.subject_concept_id == source.concept_id
                and unit.relation.object_concept_id == target.concept_id
                and normalized_text(unit.relation.predicate) == normalized_text(edge.label)), None)
            texts_list.append(exact or edge.label)
        texts = tuple(texts_list)
    else:
        raise TypeError("Unknown learning artifact payload")
    seen = set()
    claims = []
    for text in texts:
        for claim in sentences(text):
            key = normalized_text(claim)
            if key not in seen:
                claims.append(claim)
                seen.add(key)
    return tuple(claims)


class DQSCalculator:
    weights = WEIGHTS.copy()

    @staticmethod
    def calculate(scores: ComponentScores | dict) -> float | None:
        checked = ComponentScores.model_validate(scores).model_dump()
        if any(checked[key] is None for key in WEIGHTS):
            return None
        return sum(WEIGHTS[key] * checked[key] for key in WEIGHTS)


class GroundingEvaluator:
    def __init__(self, judge: ClaimJudge | None = None):
        self.judge = judge

    def evaluate(self, claims: Sequence[str], evidence: Sequence[EvidenceReference]) -> GroundingResult:
        # The gate first validates every reference against actual immutable chunks.
        source_sentences = {normalized_text(sentence) for ref in evidence for sentence in sentences(ref.quote)}
        source_quotes = {normalized_text(ref.quote) for ref in evidence}
        assessments = []
        for claim in claims:
            if normalized_text(claim) in source_sentences.union(source_quotes):
                status, method = "supported", "exact_extractive"
            elif self.judge is not None:
                status = self.judge(claim, evidence)
                if status not in {"supported", "unsupported", "uncertain"}:
                    raise ValueError("Grounding judge returned an invalid status")
                method = "injected_judge"
            else:
                status, method = "uncertain", "not_evaluated"
            assessments.append(ClaimAssessment(claim=claim, status=status, method=method))
        fully_assessed = bool(assessments) and all(item.status != "uncertain" for item in assessments)
        score = sum(item.status == "supported" for item in assessments) / len(assessments) if fully_assessed else None
        return GroundingResult(score=score, claims=tuple(assessments))


class CompletenessEvaluator:
    """Structural pedagogical completeness of validated required payload fields.

    This rubric does not pretend to measure semantic completeness of a textbook.
    Each artifact's schema requires its pedagogical parts (front/back, options/
    explanation, map nodes, summary/key-points or practice/reference-answer).
    """

    def evaluate(self, candidate: LearningContentCandidate) -> float:
        LearningContentCandidate.model_validate(candidate.model_dump(mode="json"))
        return 1.0


class ConsistencyEvaluator:
    def __init__(self, judge: ConsistencyJudge | None = None):
        self.judge = judge

    def evaluate(
        self, candidate: LearningContentCandidate, knowledge_units: Sequence[KnowledgeUnit],
        evidence: Sequence[EvidenceReference], grounding: GroundingResult,
    ) -> tuple[float | None, tuple[str, ...]]:
        known_units = {normalized_text(unit.content) for unit in knowledge_units if unit.validation_status == "valid"}
        known_source = {normalized_text(ref.quote) for ref in evidence}
        known = known_units.intersection(known_source)
        payload = candidate.payload
        if isinstance(payload, MCQContent):
            correct = next(option for option in payload.options if option.option_id == payload.correct_option_id)
            # A different option explicitly matches the known unit and explanation.
            # Inverse questions need semantic assessment rather than this rule.
            inverse = re.search(r"\b(not|incorrect|false|except|không|sai)\b|ngoại trừ", payload.question_text.casefold())
            matching_other = any(option.option_id != correct.option_id and normalized_text(option.text) in known
                                 for option in payload.options)
            if not inverse and matching_other and normalized_text(payload.explanation) in known and normalized_text(correct.text) not in known:
                return 0.0, ("mcq_correct_option_conflicts_with_supported_answer",)
        if self.judge:
            status = self.judge(candidate, knowledge_units, evidence)
            if status == "contradiction":
                return 0.0, ("confirmed_content_contradiction",)
            if status == "consistent":
                return 1.0, ()
            if status != "uncertain":
                raise ValueError("Consistency judge returned an invalid status")
            return None, ()
        # Exact extractive claims establish consistency only for this narrow rubric.
        if grounding.claims and all(claim.status == "supported" and claim.method == "exact_extractive" for claim in grounding.claims):
            return 1.0, ()
        return None, ()


class ConceptCoverageEvaluator:
    def evaluate(
        self, candidates: Sequence[LearningContentCandidate],
        reference_concept_ids: Sequence[str] | None, *, scope_id: str | None,
        method: Literal["set_of_schema_valid_candidates", "set_of_accepted_artifacts"] = "set_of_schema_valid_candidates",
    ) -> CoverageResult:
        if reference_concept_ids is None:
            return CoverageResult(scope_id=scope_id, reference_concept_ids=(), covered_concept_ids=(),
                                  missing_concept_ids=(), score=None, method="not_evaluated")
        if isinstance(reference_concept_ids, (str, bytes)) or any(not isinstance(c, str) or not c.strip() for c in reference_concept_ids):
            raise ValueError("Reference concepts must be a sequence of nonempty IDs")
        reference = set(reference_concept_ids)
        present = {concept for candidate in candidates for concept in candidate.concept_ids}
        covered, missing = reference.intersection(present), reference.difference(present)
        evaluated = bool(reference) and scope_id is not None
        return CoverageResult(
            scope_id=scope_id, reference_concept_ids=tuple(sorted(reference)),
            covered_concept_ids=tuple(sorted(covered)), missing_concept_ids=tuple(sorted(missing)),
            score=len(covered) / len(reference) if evaluated else None,
            method=method if evaluated else "not_evaluated",
        )
