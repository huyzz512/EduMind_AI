"""Saved-run benchmark tests use labelled fixtures, never real gold claims."""

import json
import sys
from datetime import datetime, timezone
from hashlib import sha256

import pytest
from pydantic import ValidationError

from edumind_ai_core.v2.contracts import (Artifact, ChapterSummary, Claim,
                                          SummaryPayload, ValidationResult)
from edumind_ai_core.v2.evaluation import (EvaluationCase, EvaluationManifest,
                                           HumanReview, HumanRubric,
                                           SavedPrediction, evaluate_manifest,
                                           render_report, verify_gold_references, main)


SOURCE_HASH = sha256(b"fixture-pdf").hexdigest()


def fixture_prediction(method="v2"):
    artifact = Artifact(artifact_id="a1", document_id="d1", kind="summary",
                        payload=SummaryPayload(title="Fixture", outline=("Topic",),
                                               chapters=(ChapterSummary(chapter="Topic", text="A source fact.",
                                                                        claim_ids=("c1",)),),
                                               display_content="A source fact."),
                        claims=(Claim(claim_id="c1", text="A source fact.", evidence_ids=("e1",)),),
                        model="fixture", prompt_version="test", source_document_hash=SOURCE_HASH)
    encoded = json.dumps(artifact.model_dump(mode="json"), ensure_ascii=False,
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return SavedPrediction(case_id="case1", method=method, artifact=artifact,
                           validation=ValidationResult(artifact_id="a1", status="accepted",
                                                       dqs=1.0, scores=None),
                           latency_ms=50, input_tokens=100, output_tokens=50,
                           prediction_sha256=sha256(encoded).hexdigest())


def test_unreviewed_saved_predictions_remain_unmeasured():
    case = EvaluationCase(case_id="case1", document_id="d1", document_sha256=SOURCE_HASH,
                          artifact_kind="summary", language="en", source_type="born_digital",
                          split="test", gold_annotation_status="draft")
    manifest = EvaluationManifest(experiment_id="fixture-exp", rubric_version="rubric-1",
                                  cases=(case,), methods=("v1", "v2"),
                                  predictions=(fixture_prediction("v1"), fixture_prediction("v2")))
    result = evaluate_manifest(manifest)
    assert result["methods"]["v2"]["latency_p95_ms"] == 50
    assert result["methods"]["v2"]["human_quality_4_of_5_rate"] is None
    assert result["methods"]["v2"]["unsupported_claim_rate"] is None
    assert "unmeasured" in render_report(result)
    assert result["gold_coverage"]["pdfs"] == 0
    assert result["candidate_coverage"]["pdfs"] == 1


def test_review_requires_frozen_human_gold_and_prediction_fingerprint():
    case = EvaluationCase(case_id="case1", document_id="d1", document_sha256=SOURCE_HASH,
                          artifact_kind="summary", language="en", source_type="born_digital",
                          split="test", gold_annotation_status="draft")
    prediction = fixture_prediction()
    review = HumanReview(case_id="case1", method="v2", prediction_sha256=prediction.prediction_sha256,
                         reviewer_ref="reviewer1", reviewed_at=datetime.now(timezone.utc),
                         rubric_version="rubric-1",
                         scores=HumanRubric(correctness=5, grounding=5, coverage=4,
                                            clarity=5, pedagogy=4, non_duplication=5),
                         unsupported_claims=0, factual_claims=1)
    with pytest.raises(ValidationError, match="human-reviewed gold"):
        EvaluationManifest(experiment_id="fixture-exp", rubric_version="rubric-1",
                           cases=(case,), methods=("v2",), predictions=(prediction,), reviews=(review,))
    reviewed = case.model_copy(update={"gold_annotation_status": "human_reviewed",
                                     "gold_annotator_ref": "gold1",
                                     "gold_reviewed_at": datetime.now(timezone.utc),
                                     "gold_ref": "gold/case1.json",
                                     "gold_sha256": sha256(b"fixture-human-approved-gold").hexdigest()})
    manifest = EvaluationManifest(experiment_id="fixture-exp", rubric_version="rubric-1",
                                  cases=(reviewed,), methods=("v2",),
                                  predictions=(prediction,), reviews=(review,))
    metrics = evaluate_manifest(manifest)["methods"]["v2"]
    assert metrics["human_quality_4_of_5_rate"] == 1
    assert metrics["unsupported_claim_rate"] == 0
    with pytest.raises(ValidationError, match="modified after hashing"):
        SavedPrediction.model_validate({**prediction.model_dump(mode="json"),
                                        "prediction_sha256": "0" * 64})


def test_evaluation_cli_writes_reproducible_unmeasured_report(tmp_path, monkeypatch):
    case = EvaluationCase(case_id="case1", document_id="d1", document_sha256=SOURCE_HASH,
                          artifact_kind="summary", language="en", source_type="born_digital",
                          split="test", gold_annotation_status="draft")
    manifest = EvaluationManifest(experiment_id="fixture-cli", rubric_version="rubric-1",
                                  cases=(case,), methods=("v2",), predictions=(fixture_prediction(),))
    source = tmp_path / "manifest.json"
    source.write_text(manifest.model_dump_json(), encoding="utf-8")
    output = tmp_path / "report"
    monkeypatch.setattr(sys, "argv", ["v2-evaluation", str(source), str(output)])
    main()
    metrics = json.loads((output / "results.json").read_text(encoding="utf-8"))
    assert metrics["methods"]["v2"]["unsupported_claim_rate"] is None
    assert metrics["gold_coverage"]["pdfs"] == 0
    assert "unmeasured" in (output / "report.md").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        main()


def test_reviewed_gold_file_must_match_hash(tmp_path):
    gold_dir = tmp_path / "gold"
    gold_dir.mkdir()
    gold_file = gold_dir / "case1.json"
    gold_file.write_bytes(b"fixture-human-approved-gold")
    case = EvaluationCase(case_id="case1", document_id="d1", document_sha256=SOURCE_HASH,
                          artifact_kind="summary", language="en", source_type="born_digital",
                          split="test", gold_annotation_status="human_reviewed",
                          gold_annotator_ref="reviewer1", gold_reviewed_at=datetime.now(timezone.utc),
                          gold_ref="gold/case1.json",
                          gold_sha256=sha256(b"fixture-human-approved-gold").hexdigest())
    manifest = EvaluationManifest(experiment_id="fixture-gold", rubric_version="rubric-1",
                                  cases=(case,), methods=("v2",), predictions=(fixture_prediction(),))
    verify_gold_references(manifest, tmp_path)
    gold_file.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_gold_references(manifest, tmp_path)
