"""Pure metadata validation and initial data preparation reporting.

This module neither opens PDFs nor verifies external rights evidence. Exact
hash checks cannot detect near-duplicate chapters or semantic data leakage.
"""

from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StrictInt

from ..contracts.base import ContractModel, Identifier, NonEmptyStr, SHA256
from ..contracts.dataset import (
    DatasetDocument,
    DatasetManifest,
    DatasetSplit,
    PermissionStatus,
    ProcessingStatus,
)

NonNegativeInt = Annotated[StrictInt, Field(ge=0)]


class ValidationIssue(ContractModel):
    code: Literal[
        "duplicate_hash",
        "rights_unverified",
        "rights_restricted",
        "missing_page_count",
        "split_hash_leakage",
    ]
    severity: Literal["warning", "error"]
    document_ids: tuple[Identifier, ...]
    message: NonEmptyStr


class DuplicateHashGroup(ContractModel):
    sha256: SHA256
    document_ids: tuple[Identifier, ...]


class SplitHashLeakage(ContractModel):
    sha256: SHA256
    development_document_ids: tuple[Identifier, ...]
    test_document_ids: tuple[Identifier, ...]


class DatasetStatistics(ContractModel):
    """All counts derive solely from supplied manifest metadata.

    ``parse_success_rate`` is parsed / attempted, where attempted is parsed,
    failed, or needs_ocr. Pending documents are not attempts. ``None`` means
    no attempt is recorded. ``total_known_pages`` excludes unknown counts and
    includes every manifest entry, including entries sharing a file hash.
    """

    total_documents: NonNegativeInt
    documents_with_known_page_count: NonNegativeInt
    documents_missing_page_count: NonNegativeInt
    total_known_pages: NonNegativeInt
    processing_status_counts: dict[ProcessingStatus, NonNegativeInt]
    permission_status_counts: dict[PermissionStatus, NonNegativeInt]
    split_counts: dict[DatasetSplit, NonNegativeInt]
    attempted_documents: NonNegativeInt
    parsed_documents: NonNegativeInt
    parse_success_rate: Annotated[float, Field(ge=0, le=1)] | None


class DataPreparationReport(ContractModel):
    """Metadata findings, not proof of actual PDF quality or benchmark results."""

    schema_version: Literal["0.1.0"] = "0.1.0"
    dataset_version: NonEmptyStr
    evaluation_status: Literal["not_evaluated", "evaluated"]
    statistics: DatasetStatistics
    duplicate_hashes: tuple[DuplicateHashGroup, ...]
    split_hash_leakage: tuple[SplitHashLeakage, ...]
    issues: tuple[ValidationIssue, ...]


def parse_dataset_manifest_json(data: bytes | str) -> DatasetManifest:
    """Validate JSON data; propagate Pydantic ValidationError for invalid input."""
    return DatasetManifest.model_validate_json(data)


def load_dataset_manifest(path: str | Path) -> DatasetManifest:
    """Read a local manifest only; file and schema errors propagate unchanged."""
    return parse_dataset_manifest_json(Path(path).read_bytes())


def validate_dataset_manifest(manifest: DatasetManifest) -> DataPreparationReport:
    """Report missing metadata, rights review, exact duplicates and split leakage.

    Identical SHA-256 values across development and test are errors. Rights
    remain unverified until the caller explicitly records a permitted status;
    merely supplying a license does not change that status. Report ordering
    follows manifest document order and is deterministic.
    """
    documents_by_hash: defaultdict[str, list[DatasetDocument]] = defaultdict(list)
    issues: list[ValidationIssue] = []
    processing_counts = dict.fromkeys(ProcessingStatus, 0)
    permission_counts = dict.fromkeys(PermissionStatus, 0)
    split_counts = dict.fromkeys(DatasetSplit, 0)
    known_page_documents = 0
    total_known_pages = 0

    for document in manifest.documents:
        documents_by_hash[document.sha256].append(document)
        processing_counts[document.processing_status] += 1
        permission_counts[document.permission_status] += 1
        split_counts[document.dataset_split] += 1
        if document.page_count is None:
            issues.append(
                ValidationIssue(
                    code="missing_page_count",
                    severity="warning",
                    document_ids=(document.document_id,),
                    message="Page count is unknown; it is excluded from total_known_pages.",
                )
            )
        else:
            known_page_documents += 1
            total_known_pages += document.page_count
        if document.permission_status == PermissionStatus.UNVERIFIED:
            issues.append(
                ValidationIssue(
                    code="rights_unverified",
                    severity="warning",
                    document_ids=(document.document_id,),
                    message="Rights require review before document processing or research use.",
                )
            )
        elif document.permission_status == PermissionStatus.RESTRICTED:
            issues.append(
                ValidationIssue(
                    code="rights_restricted",
                    severity="error",
                    document_ids=(document.document_id,),
                    message="Document is marked restricted and cannot be assumed usable.",
                )
            )

    duplicates: list[DuplicateHashGroup] = []
    leakage: list[SplitHashLeakage] = []
    for sha256, documents in documents_by_hash.items():
        if len(documents) < 2:
            continue
        document_ids = tuple(document.document_id for document in documents)
        duplicates.append(
            DuplicateHashGroup(sha256=sha256, document_ids=document_ids)
        )
        issues.append(
            ValidationIssue(
                code="duplicate_hash",
                severity="warning",
                document_ids=document_ids,
                message="Multiple entries have the same recorded SHA-256 hash.",
            )
        )
        development_ids = tuple(
            document.document_id
            for document in documents
            if document.dataset_split == DatasetSplit.DEVELOPMENT
        )
        test_ids = tuple(
            document.document_id
            for document in documents
            if document.dataset_split == DatasetSplit.TEST
        )
        if development_ids and test_ids:
            leakage.append(
                SplitHashLeakage(
                    sha256=sha256,
                    development_document_ids=development_ids,
                    test_document_ids=test_ids,
                )
            )
            issues.append(
                ValidationIssue(
                    code="split_hash_leakage",
                    severity="error",
                    document_ids=development_ids + test_ids,
                    message="Identical recorded file hashes occur in development and test.",
                )
            )

    parsed = processing_counts[ProcessingStatus.PARSED]
    attempted = len(manifest.documents) - processing_counts[ProcessingStatus.PENDING]
    statistics = DatasetStatistics(
        total_documents=len(manifest.documents),
        documents_with_known_page_count=known_page_documents,
        documents_missing_page_count=len(manifest.documents) - known_page_documents,
        total_known_pages=total_known_pages,
        processing_status_counts=processing_counts,
        permission_status_counts=permission_counts,
        split_counts=split_counts,
        attempted_documents=attempted,
        parsed_documents=parsed,
        parse_success_rate=parsed / attempted if attempted else None,
    )
    return DataPreparationReport(
        dataset_version=manifest.dataset_version,
        evaluation_status="evaluated" if manifest.documents else "not_evaluated",
        statistics=statistics,
        duplicate_hashes=tuple(duplicates),
        split_hash_leakage=tuple(leakage),
        issues=tuple(issues),
    )
