"""Actual PyMuPDF text-layer extraction with bounded caller-supplied input."""

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from ..config import AIConfig
from ..contracts.base import ContractModel
from ..contracts.documents import BoundingBox, DocumentReference, ParsedDocument, ParsedPage, TextBlock
from .interfaces import ParserError, ParserErrorCode


class PDFParseResult(ContractModel):
    """Extra metadata envelope leaves existing ParsedDocument schema unchanged."""

    parsed_document: ParsedDocument
    metadata: dict[str, str | None]
    page_rotations: tuple[int, ...]
    coordinate_system: str = "unrotated-pymupdf-points-top-left"


class PyMuPDFParser:
    def parse(self, source: bytes | Path, *, reference: DocumentReference, config: AIConfig) -> ParsedDocument:
        return self.parse_with_metadata(source, reference=reference, config=config).parsed_document

    def parse_with_metadata(self, source: bytes | Path, *, reference: DocumentReference, config: AIConfig) -> PDFParseResult:
        def fail(code: ParserErrorCode) -> None:
            raise ParserError(code, document_id=reference.document_id) from None

        if isinstance(source, Path):
            try:
                if source.stat().st_size > config.max_document_bytes:
                    fail(ParserErrorCode.TOO_LARGE)
                # Bounded read also handles a file growing between stat and read.
                with source.open("rb") as stream:
                    data = stream.read(config.max_document_bytes + 1)
            except OSError:
                fail(ParserErrorCode.IO_ERROR)
        elif isinstance(source, bytes):
            data = source
        else:
            fail(ParserErrorCode.INVALID_PDF)
        if not data:
            fail(ParserErrorCode.EMPTY_INPUT)
        if len(data) > config.max_document_bytes:
            fail(ParserErrorCode.TOO_LARGE)
        if sha256(data).hexdigest() != reference.sha256:
            fail(ParserErrorCode.HASH_MISMATCH)
        if b"%PDF-" not in data[:1024]:
            fail(ParserErrorCode.INVALID_PDF)
        try:
            import pymupdf
        except ImportError:
            fail(ParserErrorCode.DEPENDENCY_UNAVAILABLE)
        try:
            with pymupdf.open(stream=data, filetype="pdf") as document:
                if not document.is_pdf or document.page_count < 1:
                    fail(ParserErrorCode.INVALID_PDF)
                if document.needs_pass:
                    fail(ParserErrorCode.ENCRYPTED_PDF)
                if document.page_count > config.max_pages:
                    fail(ParserErrorCode.PAGE_LIMIT)
                pages = []
                rotations = []
                document_warnings = []
                if document.is_repaired:
                    document_warnings.append("pdf_repaired_by_mupdf")
                if reference.page_count is not None and reference.page_count != document.page_count:
                    document_warnings.append("declared_page_count_mismatch")
                for page_index, page in enumerate(document):
                    warnings = []
                    page_number = page_index + 1
                    rotations.append(page.rotation)
                    # Original content stream order, never claimed natural reading order.
                    extracted = page.get_text("blocks", sort=False)
                    text_blocks = [item for item in extracted if item[6] == 0 and str(item[4]).strip()]
                    raw_text = "".join(str(item[4]) for item in text_blocks)
                    blocks = []
                    offset = 0
                    for block_index, item in enumerate(text_blocks):
                        text = str(item[4])
                        blocks.append(TextBlock(
                            block_id=f"{reference.document_id}-p{page_number}-b{block_index}",
                            page_number=page_number, block_index=block_index, text=text,
                            bbox=BoundingBox(x0=float(item[0]), y0=float(item[1]), x1=float(item[2]), y1=float(item[3])),
                            raw_start=offset, raw_end=offset+len(text),
                        ))
                        offset += len(text)
                    has_images = bool(page.get_images(full=True))
                    if has_images:
                        warnings.append("images_not_transcribed")
                    if page.rotation:
                        warnings.append("rotated_page_unrotated_bbox")
                    # MuPDF can merge separate columns into a single text block.
                    # Inspect text line geometry as well; image bytes are excluded.
                    layout = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
                    line_boxes = [BoundingBox(x0=float(line["bbox"][0]), y0=float(line["bbox"][1]),
                                              x1=float(line["bbox"][2]), y1=float(line["bbox"][3]))
                                  for item in layout.get("blocks", ()) if item.get("type") == 0
                                  for line in item.get("lines", ())]
                    if len(line_boxes) > 1:
                        warnings.append("reading_order_unverified")
                    if self._possible_columns(line_boxes):
                        warnings.append("possible_multicolumn_layout")
                    # Vector graphics can be tables, plots or illustrations; flag uncertainty.
                    if page.get_drawings():
                        warnings.append("vector_graphics_or_table_not_interpreted")
                    needs_ocr = not bool(raw_text.strip())
                    if needs_ocr:
                        warnings.append("possible_scan_needs_ocr" if has_images else "no_text_layer")
                        if config.ocr_enabled:
                            fail(ParserErrorCode.OCR_UNAVAILABLE)
                    pages.append(ParsedPage(
                        page_number=page_number, raw_text=raw_text, blocks=tuple(blocks),
                        needs_ocr=needs_ocr, extraction_method="none" if needs_ocr else "text_layer",
                        warnings=tuple(warnings),
                    ))
                parsed = ParsedDocument(
                    document_id=reference.document_id, sha256=reference.sha256,
                    dataset_version=reference.dataset_version, pipeline_version=config.pipeline_version,
                    parser_version=f"pymupdf-{pymupdf.VersionBind}-blocks-v1",
                    created_at=datetime.now(timezone.utc), processing_config=config,
                    page_count=document.page_count, pages=tuple(pages),
                    status="needs_ocr" if any(p.needs_ocr for p in pages) else "parsed",
                    warnings=tuple(document_warnings),
                )
                return PDFParseResult(parsed_document=parsed, metadata=dict(document.metadata or {}), page_rotations=tuple(rotations))
        except ParserError:
            raise
        except (RuntimeError, ValueError, TypeError):
            fail(ParserErrorCode.INVALID_PDF)

    @staticmethod
    def _possible_columns(boxes: list[BoundingBox]) -> bool:
        for a in boxes:
            for b in boxes:
                if a.x1 + 10 < b.x0 and max(a.y0, b.y0) < min(a.y1, b.y1):
                    return True
        return False
