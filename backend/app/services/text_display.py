"""Presentation-only PDF cleanup. Never use this text for hashes, chunks or offsets."""
import re
import unicodedata

_BROKEN = re.compile(r"[\uE000-\uF8FF\uFFFD▯□■]")
_LABEL = re.compile(r"^\s*[\uE000-\uF8FF\uFFFD▯□■]+\s*[TPE]\s*:\s*\??\s*", re.I)
_HEADING = re.compile(r"^(?:(?:chương|phần|mục|bài|chapter|section)\s+\w|\d+(?:\.\d+)*[.)]?\s+\S)", re.I)
_BULLET = re.compile(r"^(?:[-*•–]|\d+[.)])\s+")


def sanitize_extracted_text(value: str | None) -> str:
    if not value:
        return ""
    lines = unicodedata.normalize("NFC", value).replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks, pending = [], []

    def flush():
        if pending:
            blocks.append(" ".join(pending))
            pending.clear()

    for raw in lines:
        line = _BROKEN.sub("", _LABEL.sub("", raw)).replace("\u00ad", "")
        line = re.sub(r"[\t \u00a0]+", " ", line).strip()
        if not line or re.fullmatch(r"[TPE]\s*:\s*\??", line, re.I):
            flush()
            continue
        if _HEADING.match(line) or _BULLET.match(line) or (len(line) > 5 and line.isupper()):
            flush()
            blocks.append(line)
        else:
            pending.append(line)
    flush()
    return "\n\n".join(blocks)


def useful_topic(value: str) -> str | None:
    # Broken source labels are not reliable topic candidates, even if repairable.
    if _BROKEN.search(value):
        return None
    value = re.sub(r"^[\s*#>\-•\d.)]+", "", value)
    value = " ".join(unicodedata.normalize("NFC", value).split()).strip(" :;,.!?")
    letters = [c for c in value if c.isalpha()]
    if not 3 <= len(value) <= 120 or len(letters) < 3:
        return None
    if value.casefold() in {"bức ảnh", "hình ảnh", "slide", "slides", "image", "picture", "trang", "page", "nội dung", "tài liệu", "chương", "mục lục"}:
        return None
    if re.fullmatch(r"(?:[A-Za-z]\s*[:=+?]\s*)+[A-Za-z]?", value) or value.startswith(("http://", "https://")):
        return None
    return value
