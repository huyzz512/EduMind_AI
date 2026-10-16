import json
import subprocess
import sys

import pytest

from edumind_ai_core.__main__ import main


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def demo(tmp_path):
    destination = tmp_path / "demo"
    assert main(["demo", "--output", str(destination)]) == 0
    return destination


def test_demo_produces_all_artifacts_and_never_overwrites(demo, capsys):
    summary = read(demo / "run_summary.json")
    assert summary["mode"] == "fixture_test"
    assert summary["candidate_count"] == 5
    assert summary["generation_failures"] == []
    quality = read(demo / "quality_results.json")
    assert quality["candidate_count"] == 5
    assert quality["accepted_count"] == 5
    assert read(demo / "mastery_results.json")["mode"] == "simulated_test"
    assert read(demo / "recommendation_results.json")["result"]["status"] == "insufficient_pool"
    assert read(demo / "benchmark_results.json")["provider_call_count"] == 4
    before = (demo / "parsed_document.json").read_bytes()
    assert main(["demo", "--output", str(demo)]) == 2
    assert (demo / "parsed_document.json").read_bytes() == before
    assert "file_io_error" in capsys.readouterr().err


def test_every_stage_is_callable_through_cli(demo, tmp_path):
    out = tmp_path / "stages"
    out.mkdir()
    commands = [
        ["dataset-validate", str(demo / "manifest.json"), "--root", str(demo), "--output", str(out / "dataset.json")],
        ["dataset-split", str(demo / "manifest.json"), "--output", str(out / "split.json")],
        ["pdf-parse", str(demo / "synthetic_source.pdf"), "--document-id", "synthetic-notes", "--reference", str(demo / "document_reference.json"), "--output", str(out / "parsed.json")],
        ["pdf-clean", str(out / "parsed.json"), "--output", str(out / "cleaned.json")],
        ["pdf-chunk", str(out / "cleaned.json"), "--output", str(out / "chunks.jsonl")],
        ["knowledge-extract", str(out / "chunks.jsonl"), "--permission-confirmed", "--output", str(out / "extraction.json")],
        ["embedding-build", str(out / "chunks.jsonl"), "--extraction", str(out / "extraction.json"), "--output", str(out / "index.json")],
        ["retrieval-search", str(out / "index.json"), "--extraction", str(out / "extraction.json"), "--query", "What is TCP?", "--allowed-document-id", "synthetic-notes", "--output", str(out / "context.json")],
    ]
    for args in commands:
        assert main(args) == 0, args[0]
    for kind in ("summary", "flashcard", "mcq", "mindmap", "practice_question"):
        assert main(["content-generate", str(out / "extraction.json"), "--context", str(out / "context.json"),
            "--type", kind, "--output", str(out / f"{kind}.json")]) == 0
        assert read(out / f"{kind}.json")[0]["artifact_type"] == kind
    for args in [
        ["quality-evaluate", str(out / "mcq.json"), "--extraction", str(out / "extraction.json"), "--chunks", str(out / "chunks.jsonl"), "--reference-concepts", str(demo / "reference_concepts.json"), "--scope", "cli-test", "--output", str(out / "quality.json")],
        ["bkt-simulate", str(demo / "observations.json"), "--output", str(out / "mastery.json")],
        ["recommendation-generate", str(demo / "recommendation_input.json"), "--output", str(out / "recommendations.json")],
        ["benchmark-run", str(demo / "benchmark_config.json"), "--manifest", str(demo / "manifest.json"), "--root", str(demo), "--output", str(out / "benchmark")],
        ["report-generate", str(out / "quality.json"), "--output", str(out / "quality.md")],
        ["report-generate", str(out / "benchmark/benchmark_results.json"), "--output", str(out / "benchmark.md")],
    ]:
        assert main(args) == 0, args[0]
    assert read(out / "quality.json")["accepted_count"] == 1
    assert "Candidates: 1" in (out / "quality.md").read_text(encoding="utf-8")


def test_unauthorized_retrieval_empty_context_and_no_secret_echo(demo, tmp_path, capsys):
    output = tmp_path / "forbidden.json"
    assert main(["retrieval-search", str(demo / "vector_index.json"), "--query", "TCP", "--allowed-document-id", "someone-else", "--output", str(output)]) == 1
    assert read(output)["status"] == "insufficient_context"
    assert read(output)["passages"] == []
    bad = tmp_path / "bad.json"
    bad.write_text('{"private-secret-input": "private-secret-value"}', encoding="utf-8")
    assert main(["bkt-simulate", str(bad), "--output", str(tmp_path / "error.json")]) == 2
    assert "private-secret" not in capsys.readouterr().err


def test_real_modes_are_opt_in_and_do_not_fall_back(demo, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert main(["knowledge-extract", str(demo / "chunks.jsonl"), "--permission-confirmed", "--mode", "real", "--output", str(tmp_path / "real.json")]) == 2
    assert not (tmp_path / "real.json").exists()
    assert main(["knowledge-extract", str(demo / "chunks.jsonl"), "--permission-confirmed", "--mode", "real", "--allow-paid-inference", "--output", str(tmp_path / "real.json")]) == 2
    assert "missing_api_key" in capsys.readouterr().err


def test_module_invocation_exits_and_prints_help():
    result = subprocess.run([sys.executable, "-m", "edumind_ai_core", "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    for command in ("demo", "benchmark-run", "quality-evaluate", "bkt-simulate"):
        assert command in result.stdout


def test_gold_cli_verifies_exact_quote_and_source_version(demo, tmp_path):
    parsed = read(demo / "parsed_document.json")
    evidence = dict(source_document="synthetic-notes", source_page=1, source_sha256=parsed["sha256"], quote="TCP is a transport protocol.")
    gold = {"dataset_version": parsed["dataset_version"], "rubric_version": "developer-rubric-v1", "provenance": "developer_fixture",
        "records": [dict(record_id="g1", record_type="qa_evidence", source_document="synthetic-notes", source_page=1,
            concept_id="tcp", query="What is TCP?", reference_answer=evidence["quote"], evidence=[evidence],
            split="test", annotation_status="developer_fixture")]}
    source = tmp_path / "gold.json"
    source.write_text(json.dumps(gold), encoding="utf-8")
    assert main(["gold-validate", str(source), "--parsed", str(demo / "parsed_document.json"), "--output", str(tmp_path / "gold-report.json")]) == 0
    evidence["quote"] = "Fabricated quotation."
    source.write_text(json.dumps(gold), encoding="utf-8")
    assert main(["gold-validate", str(source), "--parsed", str(demo / "parsed_document.json"), "--output", str(tmp_path / "bad-gold-report.json")]) == 1
    assert "gold_quote_not_found_at_source_page" in read(tmp_path / "bad-gold-report.json")["findings"]["g1"]
