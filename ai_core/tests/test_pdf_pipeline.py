"""Real generated PDF fixtures; no target corpus or model inference claims."""

from hashlib import sha256
import unicodedata

import pymupdf
import pytest
from pydantic import ValidationError

from edumind_ai_core.chunking import ChunkConfig, StructureAwareChunker, count_tokens
from edumind_ai_core.cleaning import (
    TextCleaner, detect_duplicate_paragraphs, detect_repeated_footers,
    detect_repeated_headers, normalize_line_breaks, normalize_unicode,
    normalize_whitespace, remove_verified_noise,
)
from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import DocumentReference, ParsedDocument, ParsedPage, TextBlock
from edumind_ai_core.contracts.source import SourceChunk, SourceSpan
from edumind_ai_core.parsing import ParserError, ParserErrorCode, PyMuPDFParser
from edumind_ai_core.pipeline import PDFPipeline


def make_pdf(pages=("Synthetic source paragraph.",), *, html=False, encrypted=False, image=False, columns=False):
    with pymupdf.open() as document:
        document.set_metadata({"title":"Synthetic fixture", "author":"EduMind developers"})
        for text in pages:
            page = document.new_page(width=600,height=800)
            if text:
                if html:
                    page.insert_htmlbox(pymupdf.Rect(40,40,550,700),text)
                else:
                    page.insert_text((40,60),text)
            if image:
                pixmap = pymupdf.Pixmap(pymupdf.csRGB,pymupdf.IRect(0,0,32,32),False)
                pixmap.clear_with(230)
                page.insert_image(pymupdf.Rect(20,20,570,760),pixmap=pixmap)
            if columns:
                page.insert_text((40,200),"Left column text")
                page.insert_text((350,200),"Right column text")
                page.draw_rect(pymupdf.Rect(20,300,570,350))
        return document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,owner_pw="fixture-owner",user_pw="fixture-pass") if encrypted else document.tobytes()


def reference(data, **kwargs):
    return DocumentReference(document_id="generated-fixture",source_ref="fixture://generated",sha256=sha256(data).hexdigest(),dataset_version="fixture-v1",**kwargs)


def parse(data, config=None):
    return PyMuPDFParser().parse(data,reference=reference(data),config=config or AIConfig())


def source_document(pages):
    parsed_pages = []
    for number, paragraphs in enumerate(pages,1):
        raw = "\n\n".join(paragraphs)
        cursor = 0
        blocks = []
        for index,text in enumerate(paragraphs):
            blocks.append(TextBlock(block_id=f"p{number}-b{index}",page_number=number,block_index=index,
                                    text=text,raw_start=cursor,raw_end=cursor+len(text)))
            cursor += len(text)+2
        parsed_pages.append(ParsedPage(page_number=number,raw_text=raw,blocks=tuple(blocks)))
    return ParsedDocument(document_id="source-fixture",sha256="a"*64,dataset_version="fixture-v1",pipeline_version="0.1.0",
                          parser_version="fixture-raw-v1",created_at="2026-10-13T00:00:00Z",processing_config=AIConfig(),
                          page_count=len(parsed_pages),pages=tuple(parsed_pages),status="parsed")


def test_actual_one_page_pdf_preserves_metadata_and_exact_raw_spans():
    data = make_pdf()
    result = PyMuPDFParser().parse_with_metadata(data,reference=reference(data),config=AIConfig())
    assert result.metadata["title"] == "Synthetic fixture"
    parsed = result.parsed_document
    assert parsed.page_count == 1 and parsed.status == "parsed"
    assert "Synthetic source paragraph." in parsed.pages[0].raw_text
    for block in parsed.pages[0].blocks:
        assert parsed.pages[0].raw_text[block.raw_start:block.raw_end] == block.text
        assert block.bbox is not None
    assert ParsedDocument.model_validate_json(parsed.model_dump_json()) == parsed


def test_path_and_bytes_have_identical_text_and_hash(tmp_path):
    data = make_pdf(("First page source.","Second page source."))
    path = tmp_path/"fixture.pdf"
    path.write_bytes(data)
    parsed = PyMuPDFParser().parse(path,reference=reference(data),config=AIConfig())
    byte_parsed = parse(data)
    assert parsed.sha256 == byte_parsed.sha256
    assert parsed.pages == byte_parsed.pages
    assert [page.page_number for page in parsed.pages] == [1,2]
    assert "First page" in parsed.pages[0].raw_text and "Second page" in parsed.pages[1].raw_text


def test_vietnamese_pdf_generated_with_bundled_html_font_preserves_diacritics():
    data = make_pdf(("<h1>Mạng máy tính</h1><p>Giao thức truyền dữ liệu và bằng chứng nguồn.</p>",),html=True)
    result = PDFPipeline().run(data,reference=reference(data))
    raw = result.parsed_document.pages[0].raw_text
    assert "Mạng máy tính" in raw
    assert "bằng chứng nguồn" in raw
    assert "Mạng máy tính" in result.chunks[0].text


@pytest.mark.parametrize("data,code",[(b"",ParserErrorCode.EMPTY_INPUT),(b"garbage",ParserErrorCode.INVALID_PDF),(b"%PDF-1.7 broken",ParserErrorCode.INVALID_PDF)])
def test_empty_nonpdf_and_corrupt_inputs_fail_without_echoing_source(data,code):
    with pytest.raises(ParserError) as caught:
        parse(data)
    assert caught.value.code == code
    assert "generated-fixture" not in str(caught.value)


def test_hash_size_page_limits_password_and_missing_path(tmp_path):
    data = make_pdf(("First", "Second"))
    cases = [
        (data,DocumentReference(document_id="x",source_ref="fixture",sha256="a"*64,dataset_version="fixture"),AIConfig(),ParserErrorCode.HASH_MISMATCH),
        (data,reference(data),AIConfig(max_document_bytes=10),ParserErrorCode.TOO_LARGE),
        (data,reference(data),AIConfig(max_pages=1),ParserErrorCode.PAGE_LIMIT),
        (tmp_path/"missing.pdf",reference(data),AIConfig(),ParserErrorCode.IO_ERROR),
    ]
    for source,ref,config,code in cases:
        with pytest.raises(ParserError) as caught:
            PyMuPDFParser().parse(source,reference=ref,config=config)
        assert caught.value.code == code
    encrypted = make_pdf(encrypted=True)
    with pytest.raises(ParserError) as caught:
        parse(encrypted)
    assert caught.value.code == ParserErrorCode.ENCRYPTED_PDF


def test_blank_and_raster_pages_report_ocr_and_optin_has_explicit_failure():
    blank = parse(make_pdf(("",)))
    raster = parse(make_pdf(("",),image=True))
    assert blank.status == raster.status == "needs_ocr"
    assert blank.pages[0].blocks == raster.pages[0].blocks == ()
    assert "possible_scan_needs_ocr" in raster.pages[0].warnings
    with pytest.raises(ParserError) as caught:
        parse(make_pdf(("",)),AIConfig(ocr_enabled=True))
    assert caught.value.code == ParserErrorCode.OCR_UNAVAILABLE


def test_multicolumn_and_graphics_return_layout_warnings():
    parsed = parse(make_pdf(("",),columns=True))
    warnings = parsed.pages[0].warnings
    assert "reading_order_unverified" in warnings
    assert "possible_multicolumn_layout" in warnings
    assert "vector_graphics_or_table_not_interpreted" in warnings


def test_declared_page_count_mismatch_warns_actual_page_count_retained():
    data=make_pdf()
    parsed=PyMuPDFParser().parse(data,reference=reference(data,page_count=2),config=AIConfig())
    assert parsed.page_count==1
    assert "declared_page_count_mismatch" in parsed.warnings


def test_normalization_keeps_vietnamese_and_paragraph_breaks():
    text=unicodedata.normalize("NFD","Mạng máy tính")
    assert normalize_unicode(text)=="Mạng máy tính"
    assert normalize_line_breaks("a\r\nb\rc")=="a\nb\nc"
    assert normalize_whitespace("  a\t b\n\n\n c  ")=="a b\n\nc"


def test_repeated_boundary_suggestions_never_remove_teaching_content():
    important="TCP provides reliable delivery and this paragraph is intentionally repeated."
    document=source_document([["EDUMIND",important,"fixture footer"],["EDUMIND",important,"fixture footer"]])
    assert len(detect_repeated_headers(document))==1
    assert len(detect_repeated_footers(document))==1
    assert any(item.normalized_text==important for item in detect_duplicate_paragraphs(document))
    cleaned=TextCleaner().clean(document)
    assert all(important in page.cleaned_text for page in cleaned.pages)
    assert document.pages[0].raw_text==cleaned.pages[0].raw_text
    assert cleaned.verified_removed_block_ids==()


def test_only_explicit_verified_blocks_removed_and_raw_never_overwritten():
    document=source_document([["header","Important content survives.","footer"]])
    cleaned=TextCleaner().clean(document,verified_noise_block_ids=("p1-b0", "p1-b2"))
    assert cleaned.pages[0].cleaned_text=="Important content survives."
    assert cleaned.pages[0].raw_text==document.pages[0].raw_text
    assert cleaned.parsed_document==document
    with pytest.raises(ValueError):
        remove_verified_noise(document.pages[0].blocks,("unknown-id",))


def test_transformed_unicode_and_whitespace_mark_raw_offsets_unknown():
    document=source_document([["  same text\n",unicodedata.normalize("NFD","Mạng máy tính"),"two   spaces"]])
    cleaned=TextCleaner().clean(document)
    assert cleaned.pages[0].blocks[0].mapping_status=="exact"
    assert cleaned.pages[0].blocks[1].mapping_status=="unknown"
    assert cleaned.pages[0].blocks[2].mapping_status=="unknown"
    chunks=StructureAwareChunker().chunk(cleaned,config=ChunkConfig(chunk_size=30,chunk_overlap=0,max_chunk_size=30))
    assert chunks[0].source_block_ids==("p1-b0","p1-b1","p1-b2")
    assert len(chunks[0].source_spans)==1
    assert "some_raw_offsets_unknown_after_normalization" in chunks[0].warnings


def test_heading_and_paragraph_boundaries_preserve_source_content():
    document=source_document([["1. Network foundations","TCP reliable transport.","UDP datagram transport.","2. Application protocols","HTTP supports web transfer."]])
    chunks=StructureAwareChunker().chunk(TextCleaner().clean(document),config=ChunkConfig(chunk_size=30,chunk_overlap=0,max_chunk_size=30))
    assert len(chunks)==2
    assert chunks[0].heading=="1. Network foundations"
    assert chunks[1].section=="2. Application protocols"
    for text in (block.text for block in document.pages[0].blocks):
        assert any(text in chunk.text for chunk in chunks)


def test_cross_page_chunk_and_exact_span_roundtrip():
    document=source_document([["first source text"],["second source text"]])
    chunk=StructureAwareChunker().chunk(TextCleaner().clean(document),config=ChunkConfig(chunk_size=10,chunk_overlap=0,max_chunk_size=10))[0]
    assert (chunk.page_from,chunk.page_to)==(1,2)
    assert chunk.source_block_ids==("p1-b0","p2-b0")
    for span in chunk.source_spans:
        raw=document.pages[span.page_number-1].raw_text
        assert raw[span.raw_start:span.raw_end]==chunk.text[span.chunk_start:span.chunk_end]
    assert SourceChunk.model_validate_json(chunk.model_dump_json())==chunk


def test_long_paragraph_word_budget_overlap_and_no_missing_tokens():
    words=[f"word{i}" for i in range(31)]
    document=source_document([[" ".join(words)]])
    chunks=StructureAwareChunker().chunk(TextCleaner().clean(document),config=ChunkConfig(chunk_size=10,chunk_overlap=3,max_chunk_size=10))
    assert all(chunk.token_count<=10 for chunk in chunks)
    assert set(" ".join(chunk.text for chunk in chunks).split())==set(words)
    for previous,current in zip(chunks,chunks[1:]):
        assert previous.text.split()[-3:]==current.text.split()[:3]
    assert [chunk.chunk_index for chunk in chunks]==list(range(len(chunks)))


def test_stable_ids_change_with_config_and_processing_lineage():
    document=source_document([["source paragraph with enough words for repeatable output"]])
    clean=TextCleaner().clean(document)
    chunker=StructureAwareChunker()
    config=ChunkConfig(chunk_size=20,chunk_overlap=0,max_chunk_size=20)
    first=chunker.chunk(clean,config=config)
    assert first==chunker.chunk(clean,config=config)
    other=chunker.chunk(clean,config=ChunkConfig(chunk_size=21,chunk_overlap=0,max_chunk_size=21))
    assert first[0].text==other[0].text and first[0].chunk_id!=other[0].chunk_id
    changed=clean.model_copy(update={"cleaner_version":"conservative-nfc-v2"})
    assert first[0].chunk_id!=chunker.chunk(changed,config=config)[0].chunk_id


@pytest.mark.parametrize("values",[{"chunk_size":0},{"chunk_size":True},{"chunk_size":10,"chunk_overlap":10},{"min_chunk_size":513},{"chunk_size":100,"max_chunk_size":50}])
def test_invalid_chunk_budgets_rejected(values):
    with pytest.raises(ValidationError):
        ChunkConfig(**values)


def test_source_chunk_rejects_blank_missing_provenance_inconsistent_count_hash_or_span():
    valid=dict(chunk_id="chunk",document_id="doc",text="source text",page_from=1,page_to=1,source_block_ids=("block",))
    assert SourceChunk(**valid).token_count==2
    for overrides in ({"text":"   "},{"source_block_ids":()},{"token_count":3},{"content_sha256":"a"*64},{"page_to":0}):
        with pytest.raises(ValidationError):
            SourceChunk(**{**valid,**overrides})
    with pytest.raises(ValidationError):
        SourceSpan(block_id="block",page_number=1,chunk_start=0,chunk_end=5)
    unknown=SourceSpan(block_id="block",page_number=1,chunk_start=0,chunk_end=5,mapping_status="unknown")
    assert unknown.raw_start is None


def test_pdf_to_chunks_real_multipage_pipeline_trace_and_blank_has_no_invented_chunks():
    data=make_pdf(("First page unique fact.","Second page different fact."))
    result=PDFPipeline(chunk_config=ChunkConfig(chunk_size=30,chunk_overlap=0,max_chunk_size=30)).run(data,reference=reference(data))
    assert len(result.chunks)==1 and result.chunks[0].page_to==2
    assert "First page unique fact." in result.chunks[0].text
    assert "Second page different fact." in result.chunks[0].text
    assert all(span.block_id in result.chunks[0].source_block_ids for span in result.chunks[0].source_spans)
    assert count_tokens(result.chunks[0].text)==result.chunks[0].token_count
    blank=make_pdf(("",))
    assert PDFPipeline().run(blank,reference=reference(blank)).chunks==()


def test_pipeline_default_chunk_policy_derives_recorded_aiconfig_budget():
    data=make_pdf((" ".join(f"word{i}" for i in range(19)),))
    result=PDFPipeline(AIConfig(chunk_size_tokens=7,chunk_overlap_tokens=2)).run(data,reference=reference(data))
    assert len(result.chunks)>=3
    assert all(chunk.token_count<=7 for chunk in result.chunks)
    for first,second in zip(result.chunks,result.chunks[1:]):
        assert first.text.split()[-2:]==second.text.split()[:2]
