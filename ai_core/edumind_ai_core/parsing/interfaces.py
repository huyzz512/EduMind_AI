"""Storage-independent parser interface; no PDF implementation in Phase 0."""

from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import DocumentReference, ParsedDocument


class ParserErrorCode(str, Enum):
    EMPTY_INPUT = "empty_input"
    INVALID_PDF = "invalid_pdf"
    ENCRYPTED_PDF = "encrypted_pdf"
    TOO_LARGE = "too_large"
    PAGE_LIMIT = "page_limit"
    IO_ERROR = "io_error"
    HASH_MISMATCH = "hash_mismatch"
    DEPENDENCY_UNAVAILABLE = "dependency_unavailable"
    OCR_UNAVAILABLE = "ocr_unavailable"


class ParserError(Exception):
    """Safe error transport without document text, source paths or credentials."""

    def __init__(self, code: ParserErrorCode, *, document_id: str) -> None:
        self.code = code
        self.document_id = document_id
        super().__init__(f"PDF parsing failed: {code.value}")


@runtime_checkable
class DocumentParser(Protocol):
    """Caller supplies approved bytes/local path after resolving storage.

    Implementations must enforce configured size/page limits, verify SHA-256
    against reference, preserve page order/raw text and use ParserError on
    failures. OCR is opt-in. This protocol is a contract, not a working parser.
    """

    def parse(
        self,
        source: bytes | Path,
        *,
        reference: DocumentReference,
        config: AIConfig,
    ) -> ParsedDocument: ...
