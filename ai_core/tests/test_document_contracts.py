"""Synthetic schema fixtures test provenance; no actual PDF parsing is claimed."""

import pytest
from pydantic import ValidationError

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import (
    BoundingBox, DocumentReference, ParsedDocument, ParsedPage, TextBlock,
)
from edumind_ai_core.parsing import ParserError, ParserErrorCode


def make_page(number=1, text="  Mạng máy tính\n\nTCP và UDP.\n"):
    return ParsedPage(
        page_number=number, raw_text=text,
        blocks=(TextBlock(
            block_id=f"fixture-p{number}-b0", page_number=number, block_index=0,
            text=text, raw_start=0, raw_end=len(text),
        ),),
    )


def make_document(pages=None, **overrides):
    pages = (make_page(),) if pages is None else pages
    values = dict(
        document_id="fixture-doc", sha256="a" * 64,
        dataset_version="fixture-v1", pipeline_version="0.1.0",
        parser_version="contract-fixture", page_count=len(pages),
        created_at="2026-10-13T00:00:00Z", processing_config=AIConfig(),
        pages=pages, status="parsed",
    )
    values.update(overrides)
    return ParsedDocument(**values)


def test_vietnamese_raw_text_whitespace_and_valid_offsets_survive_json_roundtrip():
    document = make_document()
    recovered = ParsedDocument.model_validate_json(document.model_dump_json())
    assert recovered == document
    page = recovered.pages[0]
    assert page.raw_text == "  Mạng máy tính\n\nTCP và UDP.\n"
    assert page.raw_text[page.blocks[0].raw_start:page.blocks[0].raw_end] == page.blocks[0].text


def test_two_page_document_keeps_source_order():
    document = make_document((make_page(1), make_page(2)))
    assert document.page_count == 2
    assert [block.page_number for page in document.pages for block in page.blocks] == [1, 2]


@pytest.mark.parametrize("pages,count", [
    ((make_page(2), make_page(1)), 2),
    ((make_page(1), make_page(3)), 2),
    ((make_page(1), make_page(1)), 2),
    ((make_page(1),), 2),
])
def test_misordered_missing_duplicate_pages_or_wrong_page_count_are_rejected(pages, count):
    with pytest.raises(ValidationError):
        make_document(pages, page_count=count)


@pytest.mark.parametrize("offsets", [
    {"raw_start": 0}, {"raw_start": 2, "raw_end": 1},
    {"raw_start": True, "raw_end": 3},
])
def test_partial_reversed_and_boolean_offsets_are_rejected(offsets):
    with pytest.raises(ValidationError):
        TextBlock(block_id="b", page_number=1, block_index=0, text="TCP", **offsets)


@pytest.mark.parametrize("raw_start,raw_end,text", [(0, 8, "TCP"), (0, 3, "UDP")])
def test_source_offsets_must_fit_and_match_raw_text(raw_start, raw_end, text):
    block = TextBlock(block_id="b", page_number=1, block_index=0,
                      text=text, raw_start=raw_start, raw_end=raw_end)
    with pytest.raises(ValidationError):
        ParsedPage(page_number=1, raw_text="TCP", blocks=(block,))


def test_unknown_offsets_are_kept_unknown_instead_of_invented():
    block = TextBlock(block_id="b", page_number=1, block_index=0, text="TCP")
    page = ParsedPage(page_number=1, raw_text="TCP", blocks=(block,))
    assert page.blocks[0].raw_start is None
    assert page.blocks[0].raw_end is None


def test_block_cannot_be_attached_to_a_different_page():
    with pytest.raises(ValidationError):
        ParsedPage(page_number=2, raw_text="TCP", blocks=(
            TextBlock(block_id="b", page_number=1, block_index=0, text="TCP"),
        ))


def test_duplicate_block_ids_are_rejected_across_pages():
    first = make_page(1)
    second = ParsedPage(page_number=2, raw_text="TCP", blocks=(
        TextBlock(block_id=first.blocks[0].block_id, page_number=2, block_index=0, text="TCP"),
    ))
    with pytest.raises(ValidationError, match="unique within the document"):
        make_document((first, second))


def test_empty_page_requires_ocr_and_document_cannot_claim_parsed_success():
    with pytest.raises(ValidationError, match="marked needs_ocr"):
        ParsedPage(page_number=1, raw_text="")
    scanned = ParsedPage(page_number=1, raw_text="", needs_ocr=True, extraction_method="none")
    with pytest.raises(ValidationError, match="page diagnostics"):
        make_document((scanned,))
    assert make_document((scanned,), status="needs_ocr").status == "needs_ocr"


@pytest.mark.parametrize("raw_text", ["", "  \n"])
def test_textless_pages_cannot_supply_unsupported_text_blocks(raw_text):
    with pytest.raises(ValidationError, match="cannot contain text blocks"):
        ParsedPage(page_number=1, raw_text=raw_text, needs_ocr=True, blocks=(
            TextBlock(block_id="b", page_number=1, block_index=0, text="invented block"),
        ))


def test_parser_output_requires_timezone_and_consistent_processing_lineage():
    with pytest.raises(ValidationError):
        make_document(created_at="2026-10-13T00:00:00")
    with pytest.raises(ValidationError, match="recorded processing_config"):
        make_document(pipeline_version="unrecorded-version")


@pytest.mark.parametrize("indices", [(1, 0), (0, 0)])
def test_block_indices_cannot_be_reversed_or_duplicated(indices):
    blocks = tuple(TextBlock(block_id=f"b{i}", page_number=1, block_index=index, text="TCP")
                   for i, index in enumerate(indices))
    with pytest.raises(ValidationError, match="unique and increasing"):
        ParsedPage(page_number=1, raw_text="TCP", blocks=blocks)


def test_ocr_output_must_expose_its_unverified_status():
    with pytest.raises(ValidationError, match="ocr_unverified"):
        ParsedPage(page_number=1, raw_text="TCP", extraction_method="ocr")
    assert ParsedPage(page_number=1, raw_text="TCP", extraction_method="ocr",
                      warnings=("ocr_unverified",))


@pytest.mark.parametrize("bbox", [
    dict(x0=5, y0=0, x1=1, y1=10),
    dict(x0=0, y0=0, x1=float("nan"), y1=10),
    dict(x0=True, y0=0, x1=10, y1=10),
])
def test_bbox_requires_ordered_finite_coordinates(bbox):
    with pytest.raises(ValidationError):
        BoundingBox(**bbox)


def test_document_reference_is_versioned_and_does_not_resolve_storage():
    reference = DocumentReference(document_id="fixture", source_ref="opaque://private-object",
                                  sha256="a" * 64, dataset_version="fixture-v1")
    assert DocumentReference.model_validate_json(reference.model_dump_json()) == reference
    with pytest.raises(ValidationError):
        DocumentReference.model_validate({**reference.model_dump(), "schema_version": "2.0.0"})


def test_parser_error_transports_code_without_echoing_document_identifier():
    error = ParserError(ParserErrorCode.INVALID_PDF, document_id="private-document-id")
    assert error.code == ParserErrorCode.INVALID_PDF
    assert error.document_id == "private-document-id"
    assert "private-document-id" not in str(error)
