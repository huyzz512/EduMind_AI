from hashlib import sha256
import json

import pymupdf
import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.dataset import DatasetManifest
from edumind_ai_core.embeddings import FixtureEmbeddingService
from edumind_ai_core.evaluation.benchmark import BenchmarkConfig, BenchmarkRunner
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.evaluation.gold import GoldDataset, HumanEvaluationRecord
from edumind_ai_core.evaluation.review import evaluate_saved_run


def corpus(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((40, 50), "TCP is a transport protocol.\nUDP is a datagram protocol.\nIP is a network protocol.")
    data = pdf.tobytes()
    pdf.close()
    (tmp_path / "notes.pdf").write_bytes(data)
    return DatasetManifest.model_validate(dict(dataset_version="fixture-v1", documents=[dict(
        document_id="notes", title="Developer synthetic fixture", source="developer-authored",
        sha256=sha256(data).hexdigest(), local_reference="notes.pdf", language="en", domain="testing",
        topic="networks", permission_status="permitted", permission_evidence="developer-authored test fixture",
        dataset_split="test")]))


def config(**changes):
    return BenchmarkConfig.model_validate({"experiment_id": "fixture-comparison",
        "queries": [{"query_id": "q1", "document_id": "notes", "question": "What is TCP?"}], **changes})


def test_three_methods_run_pdf_to_reports_without_api(tmp_path):
    manifest = corpus(tmp_path)
    result = BenchmarkRunner(FixtureLLMProvider(), FixtureEmbeddingService()).run(
        config(), manifest, base_directory=tmp_path, output_directory=tmp_path / "run")
    assert result["mode"] == "fixture_test"
    assert result["provider_call_count"] == 4
    assert result["model_ids"] == ["extractive-fixture-v1"]
    for method, group in result["comparison"].items():
        assert group["failure_count"] == 0
        assert group["metrics"]["generation_success_rate"]["value"] == 1
        assert group["metrics"]["correctness"]["status"] == "not_evaluated"
        assert group["metrics"]["mrr"]["value"] is None
    assert result["comparison"]["edumind"]["metrics"]["accepted_artifact_rate"]["value"] == 1
    predictions = json.loads((tmp_path / "run/raw_predictions.json").read_text(encoding="utf-8"))
    assert all(r["answer"]["answer"] == "TCP is a transport protocol." for r in predictions)
    assert predictions[0]["source_chunks"][0]["chunker_version"] == "raw-fixed-word-v1"
    assert predictions[-1]["source_chunks"][0]["chunker_version"] != "raw-fixed-word-v1"
    assert (tmp_path / "run/comparison.csv").read_text(encoding="utf-8").startswith("method,metric,")
    assert "fixture_test" in (tmp_path / "run/benchmark_report.md").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        BenchmarkRunner(FixtureLLMProvider(), FixtureEmbeddingService()).run(
            config(), manifest, base_directory=tmp_path, output_directory=tmp_path / "run")


def test_benchmark_retains_errors_raw_output_and_budget_failures(tmp_path):
    manifest = corpus(tmp_path)

    class BadProvider(FixtureLLMProvider):
        def generate(self, request):
            result = super().generate(request)
            return result.model_copy(update={"text": '{"answer":42}'})

    result = BenchmarkRunner(BadProvider(), FixtureEmbeddingService()).run(
        config(max_provider_calls=2), manifest, base_directory=tmp_path, output_directory=tmp_path / "broken")
    assert result["provider_call_count"] == 2
    assert all(group["failure_count"] == 1 for group in result["comparison"].values())
    raw = json.loads((tmp_path / "broken/provider_traces.json").read_text(encoding="utf-8"))
    assert raw[0]["response"]["text"] == '{"answer":42}'
    assert result["comparison"]["baseline_a"]["metrics"]["invalid_schema_rate"]["value"] == 1


def test_permission_split_hash_and_budget_are_enforced(tmp_path):
    manifest = corpus(tmp_path)
    runner = BenchmarkRunner(FixtureLLMProvider(), FixtureEmbeddingService())
    for change in ({"permission_status": "unverified", "permission_evidence": None}, {"dataset_split": "development"}, {"local_reference": "../outside.pdf"}):
        changed = DatasetManifest.model_validate({**manifest.model_dump(), "documents": [
            {**manifest.documents[0].model_dump(), **change}]})
        with pytest.raises(ValueError):
            runner.run(config(), changed, base_directory=tmp_path, output_directory=tmp_path / "forbidden")
        assert not (tmp_path / "forbidden").exists()
    bad_hash = manifest.model_copy(update={"documents": (manifest.documents[0].model_copy(update={"sha256": "0"*64}),)})
    result = runner.run(config(methods=["baseline_a"]), bad_hash, base_directory=tmp_path, output_directory=tmp_path / "hash")
    assert result["provider_call_count"] == 0
    assert result["error_counts"] == {"hash_mismatch": 1}


def test_real_mode_needs_explicit_authorization_and_real_embeddings(tmp_path):
    with pytest.raises(ValidationError):
        config(mode="real_model_experiment")
    manifest = corpus(tmp_path)
    with pytest.raises(ValueError, match="embedding execution mode"):
        BenchmarkRunner(FixtureLLMProvider(), FixtureEmbeddingService()).run(
            config(mode="real_model_experiment", allow_paid_inference=True), manifest,
            base_directory=tmp_path, output_directory=tmp_path / "no-real")


def test_gold_retrieval_labels_and_reviewed_correctness_are_measured(tmp_path):
    manifest = corpus(tmp_path)
    runner = BenchmarkRunner(FixtureLLMProvider(), FixtureEmbeddingService())
    runner.run(config(), manifest, base_directory=tmp_path, output_directory=tmp_path / "first")
    rows = json.loads((tmp_path / "first/raw_predictions.json").read_text(encoding="utf-8"))
    qrels = {r["method"]: [r["source_chunks"][0]["chunk_id"]] for r in rows}
    gold = GoldDataset.model_validate({"dataset_version": "fixture-v1", "rubric_version": "fixture-rubric",
        "provenance": "developer_fixture", "records": [{"record_id": "g1", "record_type": "qa_evidence",
            "source_document": "notes", "source_page": 1, "concept_id": "tcp-reference", "query": "What is TCP?",
            "reference_answer": "TCP is a transport protocol.", "split": "test", "annotation_status": "developer_fixture",
            "evidence": [{"source_document": "notes", "source_page": 1,
                "source_sha256": manifest.documents[0].sha256, "quote": "TCP is a transport protocol."}],
            "relevant_chunks_by_method": qrels, "relevance_labels_complete": True}]})
    query_config = config(queries=[{"query_id": "q1", "document_id": "notes", "question": "What is TCP?", "gold_record_id": "g1"}])
    reviews = tuple(HumanEvaluationRecord(artifact_id=f"fixture-comparison:{method}:q1", gold_record_id="g1",
        correctness="correct", grounding="supported", annotation_status="developer_fixture", rubric_version="fixture-rubric",
        concept_ids=("tcp-reference",), prediction_sha256=next(r["prediction_sha256"] for r in rows if r["method"] == method)) for method in query_config.methods)
    result = runner.run(query_config, manifest, base_directory=tmp_path, output_directory=tmp_path / "labelled",
                        gold=gold, human_evaluations=reviews)
    for method in query_config.methods:
        metrics = result["comparison"][method]["metrics"]
        assert metrics["correctness"]["value"] == 1
        assert metrics["concept_coverage"]["value"] == 1
        if method != "baseline_a":
            assert metrics["recall_at_k"]["value"] == metrics["mrr"]["value"] == 1
    corrupted = gold.model_dump()
    corrupted["records"][0]["evidence"][0]["quote"] = "Fabricated source quotation."
    result = runner.run(query_config, manifest, base_directory=tmp_path, output_directory=tmp_path / "bad-gold",
                        gold=GoldDataset.model_validate(corrupted))
    assert result["provider_call_count"] == 0
    assert all(v["failure_count"] == 1 for v in result["comparison"].values())
    changed_review = reviews[0].model_copy(update={"prediction_sha256": "0" * 64})
    with pytest.raises(ValueError, match="prediction fingerprint"):
        runner.run(query_config, manifest, base_directory=tmp_path, output_directory=tmp_path / "stale-label",
                   gold=gold, human_evaluations=(changed_review,))
    reviewed = evaluate_saved_run(tmp_path / "labelled", reviews, output_directory=tmp_path / "reviewed")
    assert reviewed["evaluation_source"]["paid_inference_rerun"] is False
    assert reviewed["provider_call_count"] == 4
    assert all(g["metrics"]["human_labelled_artifact_rate"]["value"] == 1 for g in reviewed["comparison"].values())
    with pytest.raises(ValueError, match="fingerprint"):
        evaluate_saved_run(tmp_path / "labelled", (changed_review,), output_directory=tmp_path / "bad-review")
    from edumind_ai_core.__main__ import main
    review_file = tmp_path / "annotations.json"
    review_file.write_text(json.dumps([r.model_dump(mode="json") for r in reviews]), encoding="utf-8")
    assert main(["benchmark-evaluate", str(tmp_path / "labelled"), "--human-evaluations", str(review_file),
                 "--output", str(tmp_path / "cli-review")]) == 0
