import numpy as np
import pytest

from edumind_ai_core.contracts.content import LearningContentCandidate
from edumind_ai_core.quality import ConceptCoverageEvaluator, DQSCalculator, QualityGateService
from edumind_ai_core.quality.duplicates import DuplicateDetector
from edumind_ai_core.quality.scoring import ConsistencyEvaluator, GroundingEvaluator
from test_generation_quality import generated_summary


def evaluate(candidate=None, *, refs=None, gate=None):
    original, chunk, unit, evidence = generated_summary()
    return (gate or QualityGateService()).evaluate_set([candidate or original], knowledge_units=(unit,),
        evidence=(evidence,) if refs is None else refs, chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,), coverage_scope_id="negative-tests").results[0]


def changed_answer(text, *, artifact_id="paraphrase"):
    candidate, _, _, _ = generated_summary()
    data = candidate.model_dump(mode="json")
    data["artifact_id"] = artifact_id
    data["payload"]["summary_text"] = text
    data["payload"]["key_points"] = [text]
    return LearningContentCandidate.model_validate(data)


def valid_mcq(*, artifact_id="mcq-source", question_text="Which statement defines a cell?"):
    summary, _, unit, evidence = generated_summary()
    data = summary.model_dump(mode="json")
    data.update(artifact_id=artifact_id, artifact_type="mcq", payload={
        "kind": "mcq", "question_id": artifact_id,
        "question_text": question_text,
        "options": [
            {"option_id": "a", "text": unit.content},
            {"option_id": "b", "text": "Cell is a planet."},
        ],
        "correct_option_id": "a", "explanation": unit.content,
        "concept_ids": [unit.concept_id], "difficulty": "unknown",
        "evidence_ids": [evidence.evidence_id],
    })
    return LearningContentCandidate.model_validate(data)


def test_missing_and_hallucinated_evidence_are_hard_failures():
    assert evaluate(refs=()).validation_status == "rejected"
    candidate, _, _, _ = generated_summary()
    data = candidate.model_dump(mode="json")
    data["evidence_ids"] = data["payload"]["evidence_ids"] = ["fabricated-citation"]
    result = evaluate(data)
    assert result.validation_status == "rejected"
    assert "unknown_evidence_id" in result.hard_failures
    assert result.dqs is None


def test_wrong_source_quote_and_document_are_rejected():
    _, _, _, evidence = generated_summary()
    for patch in ({"document_id": "other-document"}, {"quote": "X" * len(evidence.quote)}):
        result = evaluate(refs=(evidence.model_copy(update=patch),))
        assert result.validation_status == "rejected"
        assert result.hard_failures


def test_uncertain_paraphrase_never_becomes_grounded_without_judge():
    result = evaluate(changed_answer("Living organisms consist of cells."))
    assert result.validation_status == "needs_review"
    assert result.component_scores.grounding is None
    assert result.dqs is None
    assert all(c.status == "uncertain" for c in result.grounding_claims)


def test_explicit_unsupported_and_confirmed_contradiction_are_rejected():
    candidate = changed_answer("Cells are planets.")
    gate = QualityGateService(grounding=GroundingEvaluator(lambda *_: "unsupported"))
    result = evaluate(candidate, gate=gate)
    assert result.validation_status == "rejected"
    assert "unsupported_answer_claim" in result.rejection_reasons
    gate = QualityGateService(consistency=ConsistencyEvaluator(lambda *_: "contradiction"))
    result = evaluate(gate=gate)
    assert result.validation_status == "rejected"
    assert "confirmed_content_contradiction" in result.hard_failures


def test_wrong_mcq_answer_conflicts_with_source_and_explanation():
    summary, _, unit, evidence = generated_summary()
    data = summary.model_dump(mode="json")
    data.update(artifact_type="mcq", payload={"kind": "mcq", "question_id": "wrong-mcq",
        "question_text": "Select the definition of a cell.", "options": [
            {"option_id": "a", "text": "Cell is a planet."}, {"option_id": "b", "text": unit.content}],
        "correct_option_id": "a", "explanation": unit.content, "concept_ids": [unit.concept_id],
        "difficulty": "unknown", "evidence_ids": [evidence.evidence_id]})
    result = evaluate(data)
    assert result.validation_status == "rejected"
    assert "mcq_correct_option_conflicts_with_supported_answer" in result.hard_failures


def test_mcq_duplicate_against_existing_pool_is_rejected():
    original, chunk, unit, evidence = generated_summary()
    first = valid_mcq()
    duplicate = valid_mcq(artifact_id="mcq-duplicate")
    result = QualityGateService().evaluate_set(
        (duplicate,), knowledge_units=(unit,), evidence=(evidence,), chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,), coverage_scope_id="mcq-pool",
        existing_peers=(first,),
    ).results[0]
    assert result.validation_status == "rejected"
    assert "confirmed_duplicate_mcq" in result.hard_failures
    assert result.duplicate_matches[0].status == "confirmed_duplicate"


def test_mcq_duplicate_is_not_hidden_by_reused_provider_id():
    first = valid_mcq()
    matches = DuplicateDetector().detect(valid_mcq(), (first,))
    assert len(matches) == 1
    assert matches[0].status == "confirmed_duplicate"


def test_mcq_question_cannot_reveal_exact_answer():
    candidate, _, unit, _ = generated_summary()
    result = evaluate(valid_mcq(
        artifact_id="mcq-answer-leak",
        question_text=f"Is this the answer: {unit.content}",
    ))
    assert result.validation_status == "rejected"
    assert "mcq_answer_revealed_in_question" in result.hard_failures


def test_mindmap_short_concept_label_uses_bound_validated_unit():
    summary, chunk, unit, evidence = generated_summary()
    data = summary.model_dump(mode="json")
    data.update(artifact_id="mindmap-cell", artifact_type="mindmap", payload={
        "kind": "mindmap",
        "nodes": [{"node_id": "node-cell", "label": unit.concept_name,
                   "concept_id": unit.concept_id, "evidence_ids": [evidence.evidence_id]}],
        "edges": [],
    })
    candidate = LearningContentCandidate.model_validate(data)
    result = QualityGateService().evaluate_set(
        (candidate,), knowledge_units=(unit,), evidence=(evidence,), chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,), coverage_scope_id="mindmap",
    ).results[0]
    assert result.validation_status == "accepted"
    assert result.component_scores.grounding == 1.0
    assert "mindmap_no_sourced_relations" in result.warnings


def test_mindmap_rejects_unbound_node_and_unsourced_edge():
    summary, _, unit, evidence = generated_summary()
    data = summary.model_dump(mode="json")
    data.update(artifact_id="mindmap-invalid", artifact_type="mindmap", payload={
        "kind": "mindmap",
        "nodes": [
            {"node_id": "node-a", "label": "Invented concept",
             "concept_id": unit.concept_id, "evidence_ids": [evidence.evidence_id]},
            {"node_id": "node-b", "label": unit.concept_name,
             "concept_id": unit.concept_id, "evidence_ids": [evidence.evidence_id]},
        ],
        "edges": [{"source": "node-a", "target": "node-b", "label": "causes",
                   "evidence_ids": [evidence.evidence_id]}],
    })
    result = evaluate(LearningContentCandidate.model_validate(data))
    assert result.validation_status == "rejected"
    assert "mindmap_node_concept_mismatch" in result.hard_failures
    assert "mindmap_edge_relation_not_grounded" in result.hard_failures


@pytest.mark.parametrize("component,weight", [("grounding", .25), ("completeness", .20), ("consistency", .20),
    ("coverage", .15), ("uniqueness", .10), ("format_validity", .10)])
def test_each_original_dqs_weight_independently(component, weight):
    scores = dict.fromkeys(DQSCalculator.weights, 0.0)
    scores[component] = 1.0
    assert DQSCalculator.calculate(scores) == pytest.approx(weight)


class SimilarEmbedding:
    def embed_batch(self, texts):
        return np.array([[1., 0.], [1., 0.]])


def test_high_similarity_needs_review_and_different_meaning_can_be_dismissed():
    original, _, _, _ = generated_summary()
    opposite = changed_answer("Cell is not the basic unit of life.")
    detector = DuplicateDetector(SimilarEmbedding())
    matches = detector.detect(opposite, [original])
    assert matches[0].status == "candidate_for_review"
    assert detector.uniqueness_score(matches) is None
    assert DuplicateDetector(SimilarEmbedding(), pair_classifier=lambda *_: "different").detect(opposite, [original]) == ()
    matches = DuplicateDetector(SimilarEmbedding(), pair_classifier=lambda *_: "duplicate").detect(opposite, [original])
    assert matches[0].status == "confirmed_duplicate"


def test_normalized_duplicate_retains_negation_and_requires_same_artifact_type():
    original, _, _, _ = generated_summary()
    same = changed_answer("CELL IS THE BASIC UNIT OF LIFE.")
    assert DuplicateDetector().detect(same, [original])[0].duplicate_type == "normalized"
    assert DuplicateDetector().detect(changed_answer("Cell is not the basic unit of life."), [original]) == ()
