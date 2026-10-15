"""PDF parser contract; a PyMuPDF adapter is the next Phase 1 milestone."""

from edumind_ai_core.parsing.interfaces import DocumentParser, ParserError, ParserErrorCode

__all__ = ["DocumentParser", "ParserError", "ParserErrorCode"]
from .pymupdf_parser import PDFParseResult, PyMuPDFParser
