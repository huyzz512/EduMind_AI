"""Metadata contracts for a research dataset; no document storage or parsing."""

from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, StrictInt, model_validator

from .base import ContractModel, Identifier, NonEmptyStr, SHA256


class PermissionStatus(str, Enum):
    """A recorded rights decision, never inferred from a URL or title."""

    UNVERIFIED = "unverified"
    PERMITTED = "permitted"
    RESTRICTED = "restricted"


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    PARSED = "parsed"
    FAILED = "failed"
    NEEDS_OCR = "needs_ocr"


class DatasetSplit(str, Enum):
    UNASSIGNED = "unassigned"
    DEVELOPMENT = "development"
    TEST = "test"


class DatasetDocument(ContractModel):
    """Research metadata for one source document.

    The hash is supplied by the caller and is not verified against file bytes
    here. ``permitted`` records a human/caller rights decision backed by a
    license or permission reference; this model does not interpret licenses.
    """

    document_id: Identifier
    title: NonEmptyStr
    source: NonEmptyStr
    author: NonEmptyStr | None = None
    publisher: NonEmptyStr | None = None
    license: NonEmptyStr | None = None
    permission_status: PermissionStatus = PermissionStatus.UNVERIFIED
    permission_evidence: NonEmptyStr | None = None
    local_reference: NonEmptyStr | None = None
    storage_reference: NonEmptyStr | None = None
    sha256: SHA256
    page_count: Annotated[StrictInt, Field(ge=1)] | None = None
    language: NonEmptyStr
    domain: NonEmptyStr
    topic: NonEmptyStr
    processing_status: ProcessingStatus = ProcessingStatus.PENDING
    dataset_split: DatasetSplit = DatasetSplit.UNASSIGNED
    parser_version: NonEmptyStr | None = None
    quality_flags: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def validate_document_references(self) -> "DatasetDocument":
        if self.local_reference is None and self.storage_reference is None:
            raise ValueError("local_reference or storage_reference is required")
        if (
            self.permission_status == PermissionStatus.PERMITTED
            and self.license is None
            and self.permission_evidence is None
        ):
            raise ValueError(
                "permitted documents require license or permission_evidence"
            )
        return self


class DatasetManifest(ContractModel):
    """Versioned manifest; duplicate hashes are diagnostics, not schema errors."""

    schema_version: Literal["0.1.0"] = "0.1.0"
    dataset_version: NonEmptyStr
    documents: tuple[DatasetDocument, ...] = ()
    split_seed: Annotated[StrictInt, Field(ge=0)] | None = None
    split_method: NonEmptyStr | None = None

    @model_validator(mode="after")
    def validate_unique_document_ids(self) -> "DatasetManifest":
        document_ids = [document.document_id for document in self.documents]
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("document_id must be unique within a dataset manifest")
        if (self.split_seed is None) != (self.split_method is None):
            raise ValueError("split_seed and split_method must be recorded together")
        return self
