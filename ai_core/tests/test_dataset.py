"""Synthetic metadata unit tests; no real PDFs or benchmark measurements."""

from hashlib import sha256
from typing import Any

import pytest
from pydantic import ValidationError

from edumind_ai_core.dataset import (
    DatasetDocument,
    DatasetManifest,
    DatasetSplit,
    PermissionStatus,
    ProcessingStatus,
    load_dataset_manifest,
    parse_dataset_manifest_json,
    validate_dataset_manifest,
)


def document_metadata(
    document_id: str = "fixture-document", **overrides: Any
) -> dict[str, Any]:
    data = {
        "document_id": document_id,
        "title": "Synthetic unit-test document",
        "source": "unit-test fixture; no actual research document",
        "storage_reference": f"fixture://{document_id}",
        "sha256": sha256(document_id.encode()).hexdigest(),
        "language": "vi",
        "domain": "unit-testing",
        "topic": "metadata validation",
    }
    data.update(overrides)
    return data


def make_document(
    document_id: str = "fixture-document", **overrides: Any
) -> DatasetDocument:
    return DatasetDocument(**document_metadata(document_id, **overrides))


def test_empty_manifest_does_not_claim_evaluation_or_parse_success():
    report = validate_dataset_manifest(DatasetManifest(dataset_version="fixture-v1"))
    assert report.evaluation_status == "not_evaluated"
    assert report.statistics.total_documents == 0
    assert report.statistics.total_known_pages == 0
    assert report.statistics.parse_success_rate is None
    assert report.statistics.attempted_documents == 0
    assert report.issues == ()


def test_default_rights_are_unverified_and_never_guessed_from_license():
    document = make_document(license="synthetic license reference")
    assert document.permission_status == PermissionStatus.UNVERIFIED
    report = validate_dataset_manifest(
        DatasetManifest(dataset_version="fixture-v1", documents=(document,))
    )
    assert {issue.code for issue in report.issues} == {
        "rights_unverified",
        "missing_page_count",
    }
    assert document.author is None
    assert document.publisher is None


def test_restricted_rights_are_reported_as_error():
    report = validate_dataset_manifest(
        DatasetManifest(
            dataset_version="fixture-v1",
            documents=(make_document(permission_status="restricted"),),
        )
    )
    issue = next(issue for issue in report.issues if issue.code == "rights_restricted")
    assert issue.severity == "error"
    assert report.statistics.permission_status_counts[PermissionStatus.RESTRICTED] == 1


def test_permitted_requires_recorded_rights_evidence():
    with pytest.raises(ValidationError, match="license or permission_evidence"):
        make_document(permission_status="permitted")
    permitted = make_document(
        permission_status="permitted",
        permission_evidence="fixture-only permission decision",
    )
    assert permitted.permission_status == PermissionStatus.PERMITTED


@pytest.mark.parametrize("page_count", [True, False, 0, -1, 2.5, "2"])
def test_page_count_requires_a_positive_integer_and_rejects_bool(page_count):
    with pytest.raises(ValidationError):
        make_document(page_count=page_count)


@pytest.mark.parametrize("field", ["document_id", "title", "source", "language", "domain", "topic"])
def test_required_metadata_rejects_blank_strings(field):
    with pytest.raises(ValidationError):
        DatasetDocument(**document_metadata(**{field: "  "}))


def test_storage_or_local_reference_is_required():
    with pytest.raises(ValidationError, match="storage_reference is required"):
        make_document(storage_reference=None)
    assert make_document(storage_reference=None, local_reference="fixtures/only.pdf")


@pytest.mark.parametrize("hash_value", ["invalid", "a" * 63, "A" * 64, "g" * 64])
def test_sha256_format_is_validated(hash_value):
    with pytest.raises(ValidationError):
        make_document(sha256=hash_value)


def test_schema_rejects_unrecognised_fields_and_status():
    with pytest.raises(ValidationError):
        make_document(assumed_license="open")
    with pytest.raises(ValidationError):
        make_document(processing_status="successful")


def test_duplicate_document_ids_are_invalid_even_when_hashes_differ():
    with pytest.raises(ValidationError, match="document_id must be unique"):
        DatasetManifest(
            dataset_version="fixture-v1",
            documents=(make_document(), make_document(sha256="b" * 64)),
        )


def test_duplicate_hashes_are_allowed_in_schema_but_reported():
    manifest = DatasetManifest(
        dataset_version="fixture-v1",
        documents=(
            make_document("fixture-a", sha256="a" * 64),
            make_document("fixture-b", sha256="a" * 64),
            make_document("fixture-c", sha256="c" * 64),
        ),
    )
    report = validate_dataset_manifest(manifest)
    assert len(report.duplicate_hashes) == 1
    assert report.duplicate_hashes[0].document_ids == ("fixture-a", "fixture-b")
    assert report.split_hash_leakage == ()


def test_exact_hash_leakage_across_development_and_test_is_reported():
    manifest = DatasetManifest(
        dataset_version="fixture-v1",
        documents=(
            make_document("dev-a", sha256="a" * 64, dataset_split="development"),
            make_document("test-a", sha256="a" * 64, dataset_split="test"),
            make_document("unused-a", sha256="a" * 64),
        ),
    )
    report = validate_dataset_manifest(manifest)
    assert len(report.split_hash_leakage) == 1
    leakage = report.split_hash_leakage[0]
    assert leakage.development_document_ids == ("dev-a",)
    assert leakage.test_document_ids == ("test-a",)
    issue = next(issue for issue in report.issues if issue.code == "split_hash_leakage")
    assert issue.severity == "error"
    assert issue.document_ids == ("dev-a", "test-a")
    assert report.statistics.split_counts[DatasetSplit.UNASSIGNED] == 1


def test_statistics_use_known_pages_and_explicit_parse_attempt_denominator():
    manifest = DatasetManifest(
        dataset_version="fixture-v1",
        documents=(
            make_document("parsed-a", page_count=5, processing_status="parsed"),
            make_document("parsed-b", page_count=3, processing_status="parsed"),
            make_document("failed", processing_status="failed"),
            make_document("scan", page_count=2, processing_status="needs_ocr"),
            make_document("pending"),
        ),
    )
    report = validate_dataset_manifest(manifest)
    assert report.evaluation_status == "evaluated"
    stats = report.statistics
    assert stats.total_documents == 5
    assert stats.documents_with_known_page_count == 3
    assert stats.documents_missing_page_count == 2
    assert stats.total_known_pages == 10
    assert stats.attempted_documents == 4
    assert stats.parsed_documents == 2
    assert stats.parse_success_rate == 0.5
    assert stats.processing_status_counts[ProcessingStatus.PENDING] == 1


def test_pending_only_manifest_has_no_parse_success_measurement():
    report = validate_dataset_manifest(
        DatasetManifest(dataset_version="fixture-v1", documents=(make_document(),))
    )
    assert report.statistics.parse_success_rate is None


def test_split_metadata_is_recorded_together_and_seed_is_strict():
    with pytest.raises(ValidationError, match="recorded together"):
        DatasetManifest(dataset_version="fixture-v1", split_seed=1)
    with pytest.raises(ValidationError):
        DatasetManifest(
            dataset_version="fixture-v1", split_seed=True, split_method="fixture"
        )
    manifest = DatasetManifest(
        dataset_version="fixture-v1", split_seed=12, split_method="fixture-only assignment"
    )
    assert manifest.split_seed == 12


def test_json_manifest_and_file_loading_validate_data(tmp_path):
    manifest = DatasetManifest(
        dataset_version="fixture-v1", documents=(make_document(),)
    )
    json_data = manifest.model_dump_json()
    assert parse_dataset_manifest_json(json_data.encode()) == manifest
    path = tmp_path / "fixture-manifest.json"
    path.write_text(json_data, encoding="utf-8")
    assert load_dataset_manifest(path) == manifest
    assert validate_dataset_manifest(manifest).model_dump_json()


def test_loader_propagates_invalid_schema_and_missing_file(tmp_path):
    with pytest.raises(ValidationError):
        parse_dataset_manifest_json(b'{"documents": []}')
    with pytest.raises(FileNotFoundError):
        load_dataset_manifest(tmp_path / "does-not-exist.json")
