from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from edumind_ai_core.evaluation.gold import GoldDataset, GoldRecord, HumanEvaluationRecord
from edumind_ai_core.evaluation.metrics import (
    MetricResult, correctness, processing_latency, ratio, retrieval_metrics,
    source_coverage, weak_topic_selection_rate,
)


def gold(**changes):
    return GoldRecord.model_validate(dict(record_id="g1", record_type="qa_evidence", source_document="d1",
        source_page=1, concept_id="c1", query="What is TCP?", reference_answer="TCP is a protocol.",
        evidence=[dict(source_document="d1", source_page=1, source_sha256="a"*64, quote="TCP is a protocol.")],
        split="test", annotation_status="developer_fixture", **changes))


def test_gold_requires_evidence_and_real_review_identity():
    assert gold().model_dump(mode="json")["source_page"] == 1
    for patch in ({"evidence": []}, {"annotation_status": "human_reviewed"}, {"source_page": 2}):
        with pytest.raises(ValidationError):
            GoldRecord.model_validate({**gold().model_dump(), **patch})


def test_mcq_gold_checks_reference_answer_and_choices():
    values = {**gold().model_dump(), "record_type": "mcq", "options": {"a": "TCP is a protocol.", "b": "A number"}, "correct_option_id": "a"}
    assert GoldRecord.model_validate(values).correct_option_id == "a"
    with pytest.raises(ValidationError):
        GoldRecord.model_validate({**values, "correct_option_id": "b"})


def test_gold_rejects_duplicate_and_cross_split_hash_leakage():
    first = gold()
    for second in (first, first.model_copy(update={"record_id": "g2", "split": "development"})):
        with pytest.raises(ValidationError):
            GoldDataset(dataset_version="f1", rubric_version="r1", provenance="developer_fixture", records=(first, second))
    with pytest.raises(ValidationError):
        GoldDataset(dataset_version="f1", rubric_version="r1", provenance="human_annotated", records=(first,))


def test_retrieval_hand_calculated_and_does_not_hide_missing_hits():
    metrics = retrieval_metrics(["x", "a", "b"], ["a", "c"], k=4, labels_complete=True)
    assert metrics["recall_at_k"].value == .5
    assert metrics["precision_at_k"].value == .25
    assert metrics["mrr"].value == .5
    assert retrieval_metrics([], ["a"], k=10, labels_complete=True)["mrr"].value == 0
    assert retrieval_metrics([], [], k=3, labels_complete=True)["recall_at_k"].value is None
    assert retrieval_metrics(["a"], ["a"], k=1)["mrr"].value is None
    with pytest.raises(ValueError):
        retrieval_metrics(["a", "a"], ["a"], k=2, labels_complete=True)


@pytest.mark.parametrize("numerator,denominator", [(True, 1), (-1, 2), (1, 0), (3, 2), (float("nan"), 1)])
def test_metric_rejects_bad_counts(numerator, denominator):
    with pytest.raises(ValueError):
        ratio(numerator, denominator, method="test")


def test_counts_coverage_latency_and_unmeasured():
    assert source_coverage(["a", "a"], ["a", "b"]).value == .5
    with pytest.raises(ValueError):
        source_coverage(["unknown"], ["a"])
    assert ratio(0, 0, method="empty").status == "not_evaluated"
    assert processing_latency([2, 4]).value == 3
    assert weak_topic_selection_rate(6, 10).value == .6
    with pytest.raises(ValueError):
        processing_latency([float("inf")])
    with pytest.raises(ValidationError):
        MetricResult(status="evaluated", value=.8, numerator=1, denominator=2, method="bad")


def test_correctness_uses_reviewed_decisions_and_declares_denominator():
    base = dict(artifact_id="a1", gold_record_id="g1", correctness="correct", grounding="supported",
                annotation_status="developer_fixture", rubric_version="r1")
    fixture = HumanEvaluationRecord(**base)
    assert correctness([fixture]).value is None
    assert correctness([fixture], allow_fixture=True).value == 1
    reviewed = HumanEvaluationRecord.model_validate({**base, "annotation_status": "human_reviewed",
                "annotator_ref": "reviewer-1", "reviewed_at": datetime.now(timezone.utc)})
    uncertain = reviewed.model_copy(update={"artifact_id": "a2", "correctness": "uncertain"})
    result = correctness([reviewed, uncertain])
    assert result.value == 1 and result.denominator == 1
    with pytest.raises(ValueError):
        correctness([reviewed, reviewed])
