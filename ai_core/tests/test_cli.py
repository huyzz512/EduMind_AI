"""CLI exits and schema export are exercised through installed package imports."""

import json
from pathlib import Path

from edumind_ai_core.__main__ import SCHEMA_MODELS, main


def test_empty_manifest_cli_reports_no_inference_or_parse_metric(tmp_path, capsys):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"dataset_version":"fixture-empty","documents":[]}', encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["evaluation_status"] == "not_evaluated"
    assert report["statistics"]["parse_success_rate"] is None


def test_cli_invalid_manifest_does_not_leak_input_values(tmp_path, capsys):
    manifest = tmp_path / "private.json"
    manifest.write_text('{"dataset_version":{"secret":"private-fixture-value"}}', encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 2
    stderr = capsys.readouterr().err
    assert json.loads(stderr)["error"] == "invalid_manifest"
    assert "private-fixture-value" not in stderr


def test_cli_unknown_json_keys_are_redacted_as_private_input(tmp_path, capsys):
    manifest = tmp_path / "private-keys.json"
    manifest.write_text('{"dataset_version":"fixture", "private-key-value":{}}', encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 2
    stderr = capsys.readouterr().err
    assert "private-key-value" not in stderr
    assert json.loads(stderr)["details"][0]["loc"] == ["<unknown_field>"]


def test_cli_reports_restricted_metadata_error_and_warning_only_result(tmp_path, capsys):
    data = dict(document_id="fixture-a", title="Synthetic fixture", source="fixture only",
                storage_reference="fixture://a", sha256="a" * 64, language="vi",
                domain="testing", topic="metadata", permission_status="restricted")
    manifest = tmp_path / "metadata.json"
    manifest.write_text(json.dumps({"dataset_version": "fixture", "documents": [data]}), encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert any(issue["code"] == "rights_restricted" for issue in report["issues"])
    data["permission_status"] = "unverified"
    manifest.write_text(json.dumps({"dataset_version": "fixture", "documents": [data]}), encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 0
    assert all(issue["severity"] == "warning" for issue in json.loads(capsys.readouterr().out)["issues"])


def test_cli_split_leakage_returns_metadata_error(tmp_path, capsys):
    first = dict(document_id="dev", title="Synthetic fixture", source="fixture only",
                 storage_reference="fixture://a", sha256="a" * 64, language="vi",
                 domain="testing", topic="metadata", dataset_split="development")
    second = {**first, "document_id": "test", "dataset_split": "test"}
    manifest = tmp_path / "leakage.json"
    manifest.write_text(json.dumps({"dataset_version":"fixture", "documents":[first,second]}), encoding="utf-8")
    assert main(["validate-manifest", str(manifest)]) == 1
    assert json.loads(capsys.readouterr().out)["split_hash_leakage"]



def test_cli_missing_file_reports_io_failure(tmp_path, capsys):
    assert main(["validate-manifest", str(tmp_path / "absent.json")]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "file_io_error"


def test_cli_writes_report_json(tmp_path, capsys):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"dataset_version":"fixture-empty"}', encoding="utf-8")
    output = tmp_path / "report.json"
    assert main(["validate-manifest", str(manifest), "--output", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["statistics"]["total_documents"] == 0
    assert capsys.readouterr().out == ""


def test_schema_export_includes_required_integration_fields(tmp_path):
    assert main(["export-schemas", "--output", str(tmp_path)]) == 0
    assert len(list(tmp_path.glob("*.schema.json"))) == len(SCHEMA_MODELS)
    document_schema = json.loads((tmp_path / "ParsedDocument.schema.json").read_text(encoding="utf-8"))
    assert {"document_id", "sha256", "pages", "created_at", "processing_config"} <= set(document_schema["required"])
    assert document_schema["additionalProperties"] is False


def test_checked_in_schema_snapshots_are_current():
    # Catch changes that would leave collaborators with outdated JSON contracts.
    schema_directory = Path(__file__).parents[1] / "schemas"
    for model in SCHEMA_MODELS:
        checked_in = json.loads((schema_directory / f"{model.__name__}.schema.json").read_text(encoding="utf-8"))
        assert checked_in == model.model_json_schema(), f"Regenerate {model.__name__} schema"
