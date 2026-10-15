"""Local manifest import and byte/page validation with explicit rights status."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ..config import AIConfig
from ..contracts.base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt, PositiveInt
from ..contracts.dataset import DatasetDocument, DatasetManifest, PermissionStatus
from ..contracts.documents import DocumentReference
from ..parsing import ParserError, PyMuPDFParser

DocumentValidationStatus = Literal["valid", "invalid", "duplicate", "permission_unknown", "parsing_failed", "needs_review"]


class InvalidManifestRecord(ContractModel):
    record_number: PositiveInt
    error_codes: tuple[NonEmptyStr, ...]


class DatasetImportResult(ContractModel):
    manifest: DatasetManifest
    invalid_records: tuple[InvalidManifestRecord, ...] = ()


def load_dataset_file(path: str | Path, *, dataset_version: str | None = None) -> DatasetImportResult:
    """JSON manifest or JSONL document records; invalid records are never hidden.

    JSON must contain the existing versioned manifest envelope. JSONL contains
    one DatasetDocument per nonblank line and needs a caller-supplied version.
    Invalid envelope metadata is a fatal schema error. Individual malformed
    records are returned as numbered diagnostics without echoing private data.
    """
    source = Path(path)
    raw = source.read_text(encoding="utf-8-sig")
    if source.suffix.lower() == ".jsonl":
        if dataset_version is None:
            raise ValueError("JSONL import requires an explicit dataset_version")
        entries = []
        for line_number, line in enumerate(raw.splitlines(), 1):
            if not line.strip():
                continue
            try:
                entries.append((line_number, json.loads(line)))
            except json.JSONDecodeError:
                entries.append((line_number, None))
        envelope = {"dataset_version": dataset_version}
    else:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("JSON manifest must be an object")
        values = payload.get("documents", [])
        if not isinstance(values, list):
            raise ValueError("Manifest documents must be an array")
        entries = list(enumerate(values, 1))
        envelope = {key: value for key, value in payload.items() if key != "documents"}
    # Validate the envelope first; never repair an unsupported schema version.
    DatasetManifest.model_validate({**envelope, "documents": []})
    documents = []
    invalid = []
    ids = set()
    for record_number, payload in entries:
        try:
            document = DatasetDocument.model_validate(payload)
        except ValidationError as exc:
            invalid.append(InvalidManifestRecord(record_number=record_number,
                                                error_codes=tuple(sorted({error["type"] for error in exc.errors(include_input=False)}))))
            continue
        if document.document_id in ids:
            invalid.append(InvalidManifestRecord(record_number=record_number, error_codes=("duplicate_document_id",)))
            continue
        ids.add(document.document_id)
        documents.append(document)
    return DatasetImportResult(manifest=DatasetManifest.model_validate({**envelope,"documents":documents}), invalid_records=tuple(invalid))


def compute_file_sha256(path: str | Path, *, max_bytes: int | None = None) -> tuple[str, int]:
    """Stream checksum, enforcing optional byte ceiling without full allocation."""
    if max_bytes is not None and (isinstance(max_bytes, bool) or max_bytes < 1):
        raise ValueError("max_bytes must be a positive integer")
    digest = sha256()
    size = 0
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            size += len(block)
            if max_bytes is not None and size > max_bytes:
                raise ValueError("document_too_large")
            digest.update(block)
    return digest.hexdigest(), size


class DatasetFileFinding(ContractModel):
    document_id: Identifier
    status: DocumentValidationStatus
    issues: tuple[NonEmptyStr, ...] = ()
    actual_sha256: str | None = None
    actual_page_count: PositiveInt | None = None
    actual_bytes: NonNegativeInt | None = None
    permission_status: PermissionStatus
    topic: NonEmptyStr


class DatasetFileReport(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    dataset_version: NonEmptyStr
    findings: tuple[DatasetFileFinding, ...]
    invalid_records: tuple[InvalidManifestRecord, ...] = ()
    total_documents: NonNegativeInt
    total_verified_pages: NonNegativeInt
    status_counts: dict[str, NonNegativeInt]
    topic_counts: dict[str, NonNegativeInt]
    duplicate_groups: tuple[tuple[Identifier, ...], ...] = ()
    evaluation_type: Literal["file_validation"] = "file_validation"


class DatasetFileValidator:
    def __init__(self, config: AIConfig | None = None):
        self.config = config or AIConfig()

    def validate(self, manifest: DatasetManifest, *, base_directory: Path,
                 invalid_records: tuple[InvalidManifestRecord, ...] = ()) -> DatasetFileReport:
        root = base_directory.resolve()
        findings = []
        hash_groups: defaultdict[str, list[str]] = defaultdict(list)
        for document in manifest.documents:
            issues = []
            status: DocumentValidationStatus = "valid"
            actual_hash = None
            page_count = None
            byte_count = None
            if document.permission_status == PermissionStatus.UNVERIFIED:
                status = "permission_unknown"
                issues.append("rights_unverified_processing_skipped")
            elif document.permission_status == PermissionStatus.RESTRICTED:
                status = "invalid"
                issues.append("rights_restricted_processing_skipped")
            elif document.local_reference is None:
                status = "needs_review"
                issues.append("storage_reference_requires_caller_materialization")
            else:
                path = Path(document.local_reference)
                path = path.resolve() if path.is_absolute() else (root/path).resolve()
                # Import workflows must not access files outside the requested dataset root.
                if not path.is_relative_to(root):
                    status = "invalid"
                    issues.append("local_reference_outside_dataset_root")
                else:
                    try:
                        actual_hash, byte_count = compute_file_sha256(path, max_bytes=self.config.max_document_bytes)
                        hash_groups[actual_hash].append(document.document_id)
                        if actual_hash != document.sha256:
                            status = "invalid"
                            issues.append("sha256_mismatch")
                        else:
                            parsed = PyMuPDFParser().parse(path, reference=DocumentReference(
                                document_id=document.document_id, source_ref="caller-materialized-local-file",
                                sha256=document.sha256, dataset_version=manifest.dataset_version, page_count=document.page_count), config=self.config)
                            page_count = parsed.page_count
                            if document.page_count is not None and document.page_count != page_count:
                                status = "invalid"
                                issues.append("page_count_mismatch")
                            elif parsed.status == "needs_ocr" or parsed.warnings or any(page.warnings for page in parsed.pages):
                                status = "needs_review"
                                issues.extend(parsed.warnings)
                                issues.extend(warning for page in parsed.pages for warning in page.warnings)
                    except ParserError as exc:
                        status = "parsing_failed"
                        issues.append(exc.code.value)
                    except OSError:
                        status = "invalid"
                        issues.append("local_file_unavailable")
                    except ValueError:
                        status = "invalid"
                        issues.append("document_too_large")
            findings.append(DatasetFileFinding(document_id=document.document_id, status=status,
                                               issues=tuple(dict.fromkeys(issues)), actual_sha256=actual_hash,
                                               actual_page_count=page_count, actual_bytes=byte_count,
                                               permission_status=document.permission_status, topic=document.topic))
        groups = tuple(tuple(ids) for _, ids in sorted(hash_groups.items()) if len(ids)>1)
        duplicates = {doc_id for group in groups for doc_id in group}
        # Preserve fatal errors and rights status; exact duplicates remain a diagnostic.
        findings = [finding.model_copy(update={"status":"duplicate", "issues":finding.issues+("duplicate_actual_sha256",)})
                    if finding.document_id in duplicates and finding.status in {"valid","needs_review"} else finding for finding in findings]
        counts = Counter(finding.status for finding in findings)
        counts["invalid"] += len(invalid_records)
        return DatasetFileReport(dataset_version=manifest.dataset_version, findings=tuple(findings), invalid_records=invalid_records,
                                 total_documents=len(findings)+len(invalid_records),
                                 total_verified_pages=sum(finding.actual_page_count or 0 for finding in findings),
                                 status_counts={key:counts.get(key,0) for key in ("valid","invalid","duplicate","permission_unknown","parsing_failed","needs_review")},
                                 topic_counts=dict(Counter(document.topic for document in manifest.documents)), duplicate_groups=groups)
