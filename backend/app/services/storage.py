"""Local, private, document storage adapter (development MVP only)."""
import re
from uuid import uuid4
from pathlib import Path, PurePath, PureWindowsPath

from app.core.config import Settings

_VALID_ID = re.compile(r"^[a-f0-9]{32}$")


def _comparison_path(path: PurePath) -> PurePath:
    """Windows realpath can retain an extended prefix during concurrent mkdir.

    Normalize equivalent drive/UNC spellings only for containment comparisons;
    never reinterpret device namespaces such as GLOBALROOT as ordinary paths.
    """
    if isinstance(path, PureWindowsPath):
        value = str(path)
        if value.upper().startswith("\\\\?\\UNC\\"):
            return PureWindowsPath("\\\\" + value[8:])
        if re.match(r"^\\\\\?\\[A-Za-z]:\\", value):
            return PureWindowsPath(value[4:])
    return path


def document_path(settings: Settings, *, owner_id: str, document_id: str) -> Path:
    """Use trusted generated IDs, never filename or user-supplied storage_ref as a path."""
    if not _VALID_ID.fullmatch(owner_id) or not _VALID_ID.fullmatch(document_id):
        raise ValueError("Unsupported local storage identifier")
    root = settings.upload_dir.resolve()
    path = root / owner_id / f"{document_id}.pdf"
    if not _comparison_path(path.resolve()).is_relative_to(_comparison_path(root)):
        raise ValueError("Storage path escapes upload root")
    return path


def stage_document_deletion(settings: Settings, *, owner_id: str, document_id: str) -> tuple[Path, Path | None]:
    """Reversible rename before DB commit; never recursively remove directories."""
    source = document_path(settings, owner_id=owner_id, document_id=document_id)
    if source.is_symlink():
        raise ValueError("Unsupported storage symlink")
    if not source.exists():
        return source, None
    staged = source.with_name(f".{document_id}.delete-{uuid4().hex}")
    source.replace(staged)
    return source, staged


def delete_document_file(staged: Path | None) -> None:
    """Delete only the staged private file after database commit."""
    if staged is not None:
        staged.unlink(missing_ok=True)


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
