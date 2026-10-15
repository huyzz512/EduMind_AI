"""Chunks refer to immutable raw page text; offsets are Python characters."""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt, PositiveInt, SHA256
from ..chunking.tokenizer import TOKENIZER_VERSION, count_tokens


class SourceSpan(ContractModel):
    block_id: Identifier
    page_number: PositiveInt
    raw_start: NonNegativeInt | None = None
    raw_end: NonNegativeInt | None = None
    chunk_start: NonNegativeInt
    chunk_end: PositiveInt
    mapping_status: Literal["exact", "unknown"] = "exact"

    @model_validator(mode="after")
    def validate_ranges(self) -> "SourceSpan":
        if self.chunk_end <= self.chunk_start:
            raise ValueError("Chunk span must have positive length")
        if (self.raw_start is None) != (self.raw_end is None):
            raise ValueError("Raw offsets must be supplied together")
        if self.mapping_status == "exact" and self.raw_start is None:
            raise ValueError("Exact mapping requires raw offsets")
        if self.raw_start is not None:
            if self.raw_end <= self.raw_start:
                raise ValueError("Raw span must have positive length")
            if self.mapping_status == "exact" and self.raw_end-self.raw_start != self.chunk_end-self.chunk_start:
                raise ValueError("Exact raw and chunk spans must have equal lengths")
        return self


class SourceChunk(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    chunk_id: Identifier
    document_id: Identifier
    text: Annotated[str, Field(strict=True, min_length=1)]
    heading: NonEmptyStr | None = None
    section: NonEmptyStr | None = None
    page_from: PositiveInt
    page_to: PositiveInt
    source_block_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    source_spans: tuple[SourceSpan, ...] = ()
    chunk_index: NonNegativeInt = 0
    token_count: PositiveInt | None = None
    dataset_version: NonEmptyStr = "unspecified"
    pipeline_version: NonEmptyStr = "0.1.0"
    parser_version: NonEmptyStr = "manual-v1"
    chunker_version: NonEmptyStr = "structure-v1"
    tokenizer_version: Literal["whitespace-v1"] = TOKENIZER_VERSION
    content_sha256: SHA256 | None = None
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def validate_lineage(self) -> "SourceChunk":
        actual_tokens = count_tokens(self.text)
        if not actual_tokens:
            raise ValueError("Source chunk must contain usable text")
        if self.token_count is not None and self.token_count != actual_tokens:
            raise ValueError("token_count must match whitespace-v1 tokenizer")
        object.__setattr__(self, "token_count", actual_tokens)
        digest = sha256(self.text.encode("utf-8")).hexdigest()
        if self.content_sha256 is not None and self.content_sha256 != digest:
            raise ValueError("content_sha256 must match chunk text")
        object.__setattr__(self, "content_sha256", digest)
        if self.page_to < self.page_from:
            raise ValueError("Chunk page range is reversed")
        if len(set(self.source_block_ids)) != len(self.source_block_ids):
            raise ValueError("Source block IDs must be unique")
        previous_end = 0
        for span in self.source_spans:
            if span.block_id not in self.source_block_ids:
                raise ValueError("Span block must belong to chunk provenance")
            if not self.page_from <= span.page_number <= self.page_to:
                raise ValueError("Span page must belong to chunk page range")
            if span.chunk_end > len(self.text):
                raise ValueError("Span exceeds chunk text")
            if span.chunk_start < previous_end:
                raise ValueError("Source spans must be ordered and nonoverlapping")
            previous_end = span.chunk_end
        return self
