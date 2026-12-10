"""Product source navigation. Never infer an evidence/page relationship from an ID."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, LearningArtifact, SourceChunk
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
    ids = quality.get("evidence_ids")
    allowed = {value for value in ids if isinstance(value, str)} if isinstance(ids, list) else set()
    raw = quality.get("source_references") or []
    raw = raw if isinstance(raw, list) else []
    chunk_ids = {ref["source_chunk_id"] for ref in raw if isinstance(ref, dict) and isinstance(ref.get("source_chunk_id"), str)}
    chunks = {chunk.id: chunk for chunk in db.scalars(select(SourceChunk).where(
        SourceChunk.document_id == document_id, SourceChunk.id.in_(chunk_ids))).all()}
    references = []
    for ref in raw:
        if (not isinstance(ref, dict) or not isinstance(ref.get("evidence_id"), str)
                or ref["evidence_id"] not in allowed or ref.get("document_id") != document_id
                or not isinstance(ref.get("source_chunk_id"), str)):
            continue
        chunk = chunks.get(ref.get("source_chunk_id"))
        start, end = ref.get("chunk_start"), ref.get("chunk_end")
        first, last = ref.get("page_from"), ref.get("page_to")
        if (chunk is None or type(start) is not int or type(end) is not int
                or type(first) is not int or type(last) is not int
                or not (0 <= start < end <= len(chunk.text))
                or not (chunk.page_from <= first <= last <= chunk.page_to)
                or not isinstance(ref.get("quote"), str) or chunk.text[start:end] != ref["quote"]):
            continue
        references.append({**{key: ref[key] for key in (
            "evidence_id", "document_id", "source_chunk_id", "quote", "page_from", "page_to")},
            "display_quote": sanitize_extracted_text(ref["quote"])})
    return {"references": references, "status": "ready" if references else "source_metadata_unavailable"}
