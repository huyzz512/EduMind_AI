"""Response schemas; file bytes and private paths are never returned."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, computed_field
from app.services.text_display import sanitize_extracted_text


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    original_filename: str
    status: str
    page_count: int | None


class UploadResponse(BaseModel):
    document_id: str
    job_id: str
    status: str
    duplicate: bool = False


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    status: str
    stage: str | None
    attempt_count: int
    error_code: str | None
    error_message: str | None
    diagnostics: dict


class PageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    page_number: int
    raw_text: str
    cleaned_text: str | None
    needs_ocr: bool
    diagnostics: dict

    @computed_field
    @property
    def display_text(self) -> str:
        return sanitize_extracted_text(self.cleaned_text or self.raw_text)


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    chunk_index: int
    text: str
    heading: str | None
    page_from: int
    page_to: int
    source_block_ids: list
    source_spans: list

    @computed_field
    @property
    def display_text(self) -> str:
        return sanitize_extracted_text(self.text)
