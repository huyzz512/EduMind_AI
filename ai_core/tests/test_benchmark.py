from hashlib import sha256
import json

import pymupdf
import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.dataset import DatasetManifest
from edumind_ai_core.embeddings import FixtureEmbeddingService
from edumind_ai_core.evaluation.benchmark import BenchmarkConfig, BenchmarkRunner
from edumind_ai_core.providers.fixture import FixtureLLMProvider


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
