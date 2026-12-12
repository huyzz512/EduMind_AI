"""Source-derived navigation labels, never inferred knowledge or AI claims."""
import re
import unicodedata
from app.services.text_display import useful_topic

_BOILERPLATE = re.compile(r"(?:^edumind ai\s*/|^khái niệm (?:nguồn|đích)|^quan hệ\s*:|edumind.*(?:kiểm thử|tài liệu|test)|^(?:nguồn|source|tác giả|author|trang|page)\s*[:\d]|^\d+\s*/\s*\d+$)", re.I)

def topic_label(value):
    value = unicodedata.normalize("NFC", value or "")
    if _BOILERPLATE.search(value): return None
    value = re.sub(r"\.pdf$", "", value, flags=re.I).replace("_", " ")
    cleaned = useful_topic(value)
    if not cleaned or len(cleaned.split()) > 13: return None
    if re.search(r"\b(?:là|được định nghĩa là|ví dụ|cụ thể)\b", cleaned, re.I): return None
    if cleaned.casefold() in {"phụ lục", "giới thiệu", "kết luận", "quan hệ có dẫn chứng"}: return None
    return cleaned

def source_topics(filename, chunks, previous=(), limit=12):
    candidates=[]
    for chunk in chunks:
        values=[chunk.heading or ""]
        for line in chunk.text.splitlines():
            line=line.strip()
            if line and len(line)<=90 and not re.search(r"[.!?;:]$",line): values.append(line)
        # Extract a short subject explicitly defined by the source, never a generated subject.
        for match in re.finditer(r"(?:^|[.!?\n])\s*([A-ZÀ-ỸĐ][\w -]{2,55}?)\s+(?:là|được định nghĩa là)\b",chunk.text):
            values.append(match.group(1))
        for raw in values:
            label=topic_label(raw)
            if label:candidates.append({'label':label,'page':chunk.page_from,'chunk_id':chunk.id})
    seen=set();result=[]
    for candidate in candidates:
        key=candidate['label'].casefold()
        if key not in seen: seen.add(key);result.append(candidate)
        if len(result)==limit:return result
    source=' '.join(c.text for c in chunks).casefold()
    for raw in previous:
        label=topic_label(raw)
        if label and label.casefold() in source and label.casefold() not in seen:
            seen.add(label.casefold());result.append({'label':label,'page':None,'chunk_id':None})
            if len(result)==limit:return result
    if not result:
        label=topic_label(filename)
        if label:result.append({'label':label,'page':None,'chunk_id':None})
    return result
