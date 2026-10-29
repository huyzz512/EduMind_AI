"""Read-only source verification, not v2 generation or semantic evaluation."""
from hashlib import sha256

from app.core.config import Settings
from app.db.models import Document
from app.services.storage import document_path

class PreflightFailure(Exception):
    """Known permanent failure: only code is logged or returned."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def verify_document(document: Document, settings: Settings, *, expected_sha256: str) -> dict:
    if document.sha256 != expected_sha256:
        raise PreflightFailure("document_revision_changed")
    if document.status not in ("processed", "needs_ocr"):
        raise PreflightFailure("document_not_ready")
    try:
        path = document_path(settings, owner_id=document.owner_id, document_id=document.id)
    except ValueError:
        raise PreflightFailure("storage_identifier_invalid") from None
    total = 0
    digest = sha256()
    try:
        # Open via trusted generated identifiers, not user provided storage_ref.
        with path.open("rb") as stream:
            if not stream.read(5) == b"%PDF-":
                raise PreflightFailure("invalid_pdf_signature")
            stream.seek(0)
            while True:
                chunk = stream.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.max_upload_bytes:
                    raise PreflightFailure("document_too_large")
                digest.update(chunk)
    except FileNotFoundError:
        raise PreflightFailure("document_file_missing") from None
    if digest.hexdigest() != document.sha256:
        raise PreflightFailure("document_hash_mismatch")
    return {"document_sha256": document.sha256, "bytes_verified": total,
            "source_verified": True, "schema": "2.0.0"}
