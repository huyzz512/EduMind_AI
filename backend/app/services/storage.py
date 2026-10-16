"""Local, private, document storage adapter (development MVP only)."""
import re
from pathlib import Path

from app.core.config import Settings

_VALID_ID = re.compile(r"^[a-f0-9]{32}$")


def document_path(settings: Settings, *, owner_id: str, document_id: str) -> Path:
    """Use trusted generated IDs, never filename or user-supplied storage_ref as a path."""
    if not _VALID_ID.fullmatch(owner_id) or not _VALID_ID.fullmatch(document_id):
        raise ValueError("Unsupported local storage identifier")
    return settings.upload_dir.resolve() / owner_id / f"{document_id}.pdf"


def sanitized_filename(name: str | None) -> str:
    # Browsers may send a Windows-style path. Only retain its final name for display.
    basename = (name or "").replace("\\", "/").split("/")[-1].strip()
    if not basename or basename in {".", ".."} or len(basename) > 255:
        raise ValueError("Invalid PDF filename")
    if any(ord(ch) < 32 for ch in basename):
        raise ValueError("Invalid PDF filename")
    if not basename.lower().endswith(".pdf"):
        raise ValueError("Only PDF files are allowed")
    return basename


def storage_reference(*, owner_id: str, document_id: str) -> str:
    """Opaque string passed to AI, not a public file URL."""
    return f"local:documents/{owner_id}/{document_id}.pdf"
