"""Page and block contracts preserve extracted text and honest provenance."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.dataset import PermissionStatus

from edumind_ai_core.contracts.base import (
    SHA256,
    ContractModel,
    Identifier,
    NonEmptyStr,
    NonNegativeInt,
    PositiveInt,
)

FiniteFloat = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class DocumentReference(ContractModel):
    """An opaque storage reference; the AI schema does not fetch or authorize it."""

    schema_version: Literal["0.1.0"] = "0.1.0"
    document_id: Identifier
    source_ref: NonEmptyStr
    sha256: SHA256
    dataset_version: NonEmptyStr
    title: NonEmptyStr | None = None
    language: NonEmptyStr | None = None
    page_count: PositiveInt | None = None


class DocumentInput(ContractModel):
    """JSON request metadata; PDF bytes/path are supplied separately by the caller."""

    schema_version: Literal["0.1.0"] = "0.1.0"
    reference: DocumentReference
    permission_status: PermissionStatus = PermissionStatus.UNVERIFIED
    permission_evidence: NonEmptyStr | None = None
    content_type: Literal["application/pdf"] = "application/pdf"

    @model_validator(mode="after")
    def explicit_rights_decision(self) -> "DocumentInput":
        if self.permission_status == PermissionStatus.PERMITTED and self.permission_evidence is None:
            raise ValueError("Permitted input requires a recorded permission decision")
        return self


class BoundingBox(ContractModel):
    """PDF page coordinates; negative coordinates are allowed, NaN is not."""

    x0: FiniteFloat
    y0: FiniteFloat
    x1: FiniteFloat
    y1: FiniteFloat

    @model_validator(mode="after")
    def validate_order(self) -> "BoundingBox":
        if self.x1 < self.x0 or self.y1 < self.y0:
            raise ValueError("Bounding box coordinates are reversed")
        return self


class TextBlock(ContractModel):
    """Raw character offsets, when known, are half-open [start, end)."""

    block_id: Identifier
    page_number: PositiveInt
    block_index: NonNegativeInt
    text: Annotated[str, Field(strict=True, min_length=1)]
    bbox: BoundingBox | None = None
    raw_start: NonNegativeInt | None = None
    raw_end: NonNegativeInt | None = None

    @model_validator(mode="after")
    def validate_offsets(self) -> "TextBlock":
        if (self.raw_start is None) != (self.raw_end is None):
            raise ValueError("Provide both raw_start and raw_end, or neither")
        if self.raw_start is not None and self.raw_end <= self.raw_start:
            raise ValueError("raw_end must be greater than raw_start")
        return self


class ParsedPage(ContractModel):
    page_number: PositiveInt
    raw_text: Annotated[str, Field(strict=True)]
    blocks: tuple[TextBlock, ...] = ()
    needs_ocr: StrictBool = False
    extraction_method: Literal["text_layer", "ocr", "none"] = "text_layer"
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def validate_source_mapping(self) -> "ParsedPage":
        indices = [block.block_index for block in self.blocks]
        if indices != sorted(set(indices)):
            raise ValueError("Block indices must be unique and increasing")
        ids = [block.block_id for block in self.blocks]
        if len(ids) != len(set(ids)):
            raise ValueError("Block IDs must be unique on a page")
        for block in self.blocks:
            if block.page_number != self.page_number:
                raise ValueError("Block page_number must match its parent page")
            if block.raw_start is not None:
                if block.raw_end > len(self.raw_text):
                    raise ValueError("Block offset exceeds raw_text length")
                if self.raw_text[block.raw_start:block.raw_end] != block.text:
                    raise ValueError("Block offsets do not match raw source text")
        if not self.raw_text.strip() and not self.needs_ocr:
            raise ValueError("Pages without usable text must be marked needs_ocr")
        if not self.raw_text.strip() and self.blocks:
            raise ValueError("Pages without usable raw text cannot contain text blocks")
        if self.extraction_method == "none" and (self.raw_text.strip() or self.blocks):
            raise ValueError("extraction_method=none cannot contain extracted text")
        if self.extraction_method == "ocr" and "ocr_unverified" not in self.warnings:
            raise ValueError("OCR output must include the ocr_unverified warning")
        return self


class ParsedDocument(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    document_id: Identifier
    sha256: SHA256
    dataset_version: NonEmptyStr
    pipeline_version: NonEmptyStr
    parser_version: NonEmptyStr
    created_at: AwareDatetime
    processing_config: AIConfig
    page_count: PositiveInt
    pages: tuple[ParsedPage, ...]
    status: Literal["parsed", "needs_ocr"]
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def validate_pages(self) -> "ParsedDocument":
        if self.pipeline_version != self.processing_config.pipeline_version:
            raise ValueError("pipeline_version must match the recorded processing_config")
        if len(self.pages) != self.page_count:
            raise ValueError("page_count must match the number of pages")
        if [page.page_number for page in self.pages] != list(range(1, self.page_count + 1)):
            raise ValueError("Pages must be contiguous, one-based and ordered")
        ids = [block.block_id for page in self.pages for block in page.blocks]
        if len(ids) != len(set(ids)):
            raise ValueError("Block IDs must be unique within the document")
        expected_status = "needs_ocr" if any(page.needs_ocr for page in self.pages) else "parsed"
        if self.status != expected_status:
            raise ValueError("Document status must agree with its page diagnostics")
        return self
