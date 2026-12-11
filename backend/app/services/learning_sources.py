"""Product source navigation. Never infer an evidence/page relationship from an ID."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentPage, LearningArtifact, SourceChunk
from app.services.text_display import sanitize_extracted_text


def source_snapshot(document: Document, evidence, evidence_ids) -> dict:
    allowed = set(evidence_ids)
    return {
        "source_revision_sha256": document.sha256,
        "source_references": [ref.model_dump(mode="json") for ref in evidence
                              if ref.evidence_id in allowed and ref.document_id == document.id],
    }


def artifact_sources(db: Session, owner_id: str, document_id: str, artifact_id: str) -> dict:
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == owner_id))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    artifact = db.scalar(select(LearningArtifact).where(
        LearningArtifact.id == artifact_id, LearningArtifact.document_id == document_id,
        LearningArtifact.validation_status == "accepted"))
    if artifact is None:
        raise HTTPException(status_code=404, detail="Learning source not found")
    quality = artifact.quality_json if isinstance(artifact.quality_json, dict) else {}
    if quality.get("source_revision_sha256") != document.sha256:
        return {"references": [], "status": "source_metadata_unavailable"}
    raw = quality.get("source_references") or []
    raw = raw if isinstance(raw, list) else []
    chunk_ids = {ref["source_chunk_id"] for ref in raw if isinstance(ref, dict) and isinstance(ref.get("source_chunk_id"), str)}
    chunks = {chunk.id: chunk for chunk in db.scalars(select(SourceChunk).where(
        SourceChunk.document_id == document_id, SourceChunk.id.in_(chunk_ids))).all()}
    result = verified_source_references(document, artifact, chunks)
    page_numbers = {span.get("page_number") for chunk in chunks.values() for span in (chunk.source_spans or [])
                    if isinstance(span, dict) and type(span.get("page_number")) is int}
    pages = {page.page_number: page for page in db.scalars(select(DocumentPage).where(
        DocumentPage.document_id == document.id, DocumentPage.page_number.in_(page_numbers))).all()} if page_numbers else {}
    by_id = {ref.get("evidence_id"): ref for ref in raw if isinstance(ref, dict) and isinstance(ref.get("evidence_id"), str)}
    for ref in result["references"]:
        original = by_id[ref["evidence_id"]]
        chunk = chunks[ref["source_chunk_id"]]
        target = exact_reader_target(chunk, original, pages)
        if target is not None: ref["reader_target"] = target
    return result


def exact_reader_target(chunk, evidence, pages):
    """Use existing exact Python-character spans, including a quote crossing pages.

    Only an actual substring of the persisted raw page can become a navigation anchor.
    Unknown mappings fall back to the reader's unambiguous quote search.
    """
    start, end = evidence.get("chunk_start"), evidence.get("chunk_end")
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(chunk.text)
            or type(evidence.get("page_from")) is not int or type(evidence.get("page_to")) is not int): return None
    for span in chunk.source_spans or []:
        if not isinstance(span, dict) or span.get("mapping_status") != "exact": continue
        number = span.get("page_number")
        if type(number) is not int or not evidence["page_from"] <= number <= evidence["page_to"]: continue
        page = pages.get(number)
        values = [span.get(key) for key in ("chunk_start", "chunk_end", "raw_start", "raw_end")]
        if page is None or any(type(value) is not int for value in values): continue
        chunk_start, chunk_end, raw_start, raw_end = values
        raw = page.raw_text or ""
        if not (0 <= chunk_start < chunk_end <= len(chunk.text) and 0 <= raw_start < raw_end <= len(raw)
                and raw_end - raw_start == chunk_end - chunk_start): continue
        if raw[raw_start:raw_end] != chunk.text[chunk_start:chunk_end]: continue
        first, last = max(start, chunk_start), min(end, chunk_end)
        if first >= last: continue
        quote = chunk.text[first:last]
        offset = raw_start + first - chunk_start
        if quote.strip() and (page.raw_text or "")[offset:offset + len(quote)] == quote:
            return {"page": page.page_number, "quote": quote, "chunkId": chunk.id,
                "rawStart": offset, "rawEnd": offset + len(quote)}
    return None


def verified_source_references(document, artifact, chunks):
    """Same provenance checks for a single reader and batched community validation."""
    quality = artifact.quality_json if isinstance(artifact.quality_json, dict) else {}
    if quality.get("source_revision_sha256") != document.sha256 or artifact.validation_status != "accepted":
        return {"references": [], "status": "source_metadata_unavailable"}
    raw = quality.get("source_references") or []
    raw = raw if isinstance(raw, list) else []
    ids = quality.get("evidence_ids")
    allowed = {value for value in ids if isinstance(value, str)} if isinstance(ids, list) else set()
    references = []
    for ref in raw:
        if (not isinstance(ref, dict) or not isinstance(ref.get("evidence_id"), str)
                or ref["evidence_id"] not in allowed or ref.get("document_id") != document.id
                or not isinstance(ref.get("source_chunk_id"), str)):
            continue
        chunk = chunks.get(ref.get("source_chunk_id"))
        start, end = ref.get("chunk_start"), ref.get("chunk_end")
        first, last = ref.get("page_from"), ref.get("page_to")
        if (chunk is None or chunk.document_id != document.id or type(start) is not int or type(end) is not int
                or type(first) is not int or type(last) is not int
                or not (0 <= start < end <= len(chunk.text))
                or not (chunk.page_from <= first <= last <= chunk.page_to)
                or not isinstance(ref.get("quote"), str) or chunk.text[start:end] != ref["quote"]):
            continue
        references.append({**{key: ref[key] for key in (
            "evidence_id", "document_id", "source_chunk_id", "quote", "page_from", "page_to")},
            "chunk_index": chunk.chunk_index,
            "display_quote": sanitize_extracted_text(ref["quote"])})
    return {"references": references, "status": "ready" if references else "source_metadata_unavailable"}
