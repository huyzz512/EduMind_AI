"""Conservative cleaning; recurring content is suggested, never auto-deleted."""

from collections import defaultdict
import re
import unicodedata
from typing import Literal

from pydantic import model_validator

from ..contracts.base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt, PositiveInt
from ..contracts.documents import ParsedDocument, TextBlock

CLEANER_VERSION = "conservative-nfc-v1"


def normalize_unicode(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def normalize_line_breaks(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def normalize_whitespace(text: str) -> str:
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in normalize_line_breaks(text).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


class NoiseSuggestion(ContractModel):
    kind: Literal["header", "footer"]
    normalized_text: NonEmptyStr
    block_ids: tuple[Identifier, ...]
    pages: tuple[PositiveInt, ...]
    removal_requires_verification: Literal[True] = True


class DuplicateParagraph(ContractModel):
    normalized_text: NonEmptyStr
    block_ids: tuple[Identifier, ...]
    pages: tuple[PositiveInt, ...]


class CleanBlock(ContractModel):
    block_id: Identifier
    page_number: PositiveInt
    raw_text: str
    cleaned_text: str
    raw_start: NonNegativeInt | None = None
    raw_end: NonNegativeInt | None = None
    mapping_status: Literal["exact", "unknown"]
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def validate_mapping(self) -> "CleanBlock":
        if (self.raw_start is None) != (self.raw_end is None):
            raise ValueError("Provide both raw offsets or neither")
        if self.mapping_status == "unknown" and self.raw_start is not None:
            raise ValueError("Unknown normalized mapping must not supply raw offsets")
        if self.mapping_status == "exact":
            if self.raw_start is None or self.raw_end-self.raw_start != len(self.cleaned_text):
                raise ValueError("Exact clean mapping must match cleaned text length")
        return self


class CleanPage(ContractModel):
    page_number: PositiveInt
    raw_text: str
    cleaned_text: str
    blocks: tuple[CleanBlock, ...]
    warnings: tuple[NonEmptyStr, ...] = ()


class CleanDocument(ContractModel):
    parsed_document: ParsedDocument
    pages: tuple[CleanPage, ...]
    cleaner_version: NonEmptyStr = CLEANER_VERSION
    noise_suggestions: tuple[NoiseSuggestion, ...] = ()
    duplicate_paragraphs: tuple[DuplicateParagraph, ...] = ()
    verified_removed_block_ids: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def validate_raw_source(self) -> "CleanDocument":
        if len(self.pages) != len(self.parsed_document.pages):
            raise ValueError("Cleaned document must retain every source page")
        known = {block.block_id for page in self.parsed_document.pages for block in page.blocks}
        removed = set(self.verified_removed_block_ids)
        if not removed.issubset(known):
            raise ValueError("Noise removal references unknown source blocks")
        for cleaned, raw in zip(self.pages, self.parsed_document.pages):
            if cleaned.page_number != raw.page_number or cleaned.raw_text != raw.raw_text:
                raise ValueError("Cleaned page must preserve raw page and order")
            originals = {block.block_id:block for block in raw.blocks}
            if tuple(block.block_id for block in cleaned.blocks) != tuple(block.block_id for block in raw.blocks if block.block_id not in removed):
                raise ValueError("Cleaned blocks must preserve source order except verified removals")
            for block in cleaned.blocks:
                original = originals[block.block_id]
                if block.page_number != raw.page_number or block.raw_text != original.text:
                    raise ValueError("Cleaned block must preserve immutable original text")
                if block.mapping_status == "exact":
                    if raw.raw_text[block.raw_start:block.raw_end] != block.cleaned_text:
                        raise ValueError("Cleaned raw mapping does not match source page")
            if cleaned.cleaned_text != "\n\n".join(block.cleaned_text for block in cleaned.blocks if block.cleaned_text):
                raise ValueError("Cleaned page text must match its ordered cleaned blocks")
        return self

    @property
    def document_id(self) -> str:
        return self.parsed_document.document_id


def _detect_boundary(document: ParsedDocument, kind: str, minimum_pages: int) -> tuple[NoiseSuggestion, ...]:
    if isinstance(minimum_pages, bool) or minimum_pages < 2:
        raise ValueError("Boundary repetition requires at least two distinct pages")
    grouped: defaultdict[str, list[TextBlock]] = defaultdict(list)
    for page in document.pages:
        if not page.blocks:
            continue
        block = page.blocks[0] if kind == "header" else page.blocks[-1]
        value = normalize_whitespace(normalize_unicode(block.text))
        # Full teaching paragraphs are retained and not suggested as boundary noise.
        if value and len(value) <= 160 and len(value.split()) <= 20 and "\n\n" not in value:
            grouped[value].append(block)
    return tuple(NoiseSuggestion(kind=kind, normalized_text=value, block_ids=tuple(b.block_id for b in blocks), pages=tuple(b.page_number for b in blocks))
                 for value, blocks in sorted(grouped.items()) if len({b.page_number for b in blocks}) >= minimum_pages)


def detect_repeated_headers(document: ParsedDocument, minimum_pages: int = 2) -> tuple[NoiseSuggestion, ...]:
    return _detect_boundary(document, "header", minimum_pages)


def detect_repeated_footers(document: ParsedDocument, minimum_pages: int = 2) -> tuple[NoiseSuggestion, ...]:
    return _detect_boundary(document, "footer", minimum_pages)


def detect_duplicate_paragraphs(document: ParsedDocument) -> tuple[DuplicateParagraph, ...]:
    grouped: defaultdict[str, list[TextBlock]] = defaultdict(list)
    for page in document.pages:
        for block in page.blocks:
            for paragraph in re.split(r"\n\s*\n", normalize_unicode(block.text)):
                text = normalize_whitespace(paragraph)
                if text:
                    grouped[text].append(block)
    return tuple(DuplicateParagraph(normalized_text=text, block_ids=tuple(b.block_id for b in blocks), pages=tuple(b.page_number for b in blocks))
                 for text, blocks in sorted(grouped.items()) if len(blocks) > 1)


def remove_verified_noise(blocks: tuple[TextBlock, ...], verified_block_ids: tuple[str, ...]) -> tuple[TextBlock, ...]:
    """Remove only IDs explicitly approved by the caller; no frequency inference."""
    known = {block.block_id for block in blocks}
    if not set(verified_block_ids).issubset(known):
        raise ValueError("Verified noise references an unknown source block")
    excluded = set(verified_block_ids)
    return tuple(block for block in blocks if block.block_id not in excluded)


class TextCleaner:
    def clean(self, document: ParsedDocument, *, verified_noise_block_ids: tuple[str, ...] = ()) -> CleanDocument:
        all_blocks = tuple(block for page in document.pages for block in page.blocks)
        retained = {block.block_id for block in remove_verified_noise(all_blocks, verified_noise_block_ids)}
        pages = []
        for page in document.pages:
            blocks = []
            for block in page.blocks:
                if block.block_id not in retained:
                    continue
                normalized = normalize_whitespace(normalize_unicode(block.text))
                # Keep a reliable offset when changes only trim contiguous boundary whitespace.
                trimmed = block.text.strip()
                exact = normalized == trimmed and block.raw_start is not None
                raw_start = block.raw_start + len(block.text)-len(block.text.lstrip()) if exact else None
                raw_end = raw_start+len(normalized) if exact else None
                blocks.append(CleanBlock(
                    block_id=block.block_id, page_number=block.page_number, raw_text=block.text,
                    cleaned_text=normalized, raw_start=raw_start, raw_end=raw_end,
                    mapping_status="exact" if exact else "unknown",
                    warnings=() if exact else ("raw_offsets_unknown_after_normalization",),
                ))
            pages.append(CleanPage(page_number=page.page_number, raw_text=page.raw_text,
                                   cleaned_text="\n\n".join(b.cleaned_text for b in blocks if b.cleaned_text),
                                   blocks=tuple(blocks), warnings=page.warnings))
        return CleanDocument(parsed_document=document, pages=tuple(pages),
                             noise_suggestions=detect_repeated_headers(document)+detect_repeated_footers(document),
                             duplicate_paragraphs=detect_duplicate_paragraphs(document),
                             verified_removed_block_ids=tuple(sorted(set(verified_noise_block_ids))))
