"""Owner-scoped observations from persisted pipeline data, never invented OCR accuracy."""
from collections import Counter
import math
import re
from sqlalchemy import select, func
from app.db.models import (DocumentPage, SourceChunk, LearningArtifact, ProcessingJob,
                           ChunkEmbedding, AIJobV2, AIGenerationRunV2, KnowledgeUnitV2, DocumentAIState)
from app.services.retrieval_pg import chunk_from_db

_BROKEN = re.compile(r"[\u0000\uE000-\uF8FF\uFFFD▯□■]")
_CODE = re.compile(r"^[a-z][a-z0-9_]{0,95}$")


def page_observation(page):
    diagnostics = page.diagnostics or {}
    text = page.raw_text or ""
    characters = sum(not char.isspace() for char in text)
    broken = len(_BROKEN.findall(text))
    warnings = {code for code in [*(diagnostics.get("warnings") or []), *(diagnostics.get("cleaning_warnings") or [])]
                if isinstance(code, str) and _CODE.fullmatch(code)}
    if page.needs_ocr: warnings.add("needs_ocr")
    if not characters: warnings.add("no_extracted_text")
    if broken: warnings.add("broken_font_characters")
    confidence = diagnostics.get("extraction_confidence")
    confidence = confidence if type(confidence) in (int, float) and math.isfinite(confidence) and 0 <= confidence <= 1 else None
    integrity = (characters - broken) / characters if characters else None
    return {"page_number": page.page_number, "needs_ocr": page.needs_ocr,
        "character_count": characters, "broken_character_count": broken,
        "extraction_confidence": confidence, "character_integrity": integrity,
        "warnings": sorted(warnings), "cleaning_change_count": diagnostics.get("cleaning_change_count"),
        "extraction_method": diagnostics.get("extraction_method")}


def document_quality_report(db, document):
    pages = db.scalars(select(DocumentPage).where(DocumentPage.document_id == document.id)
                       .order_by(DocumentPage.page_number)).all()
    chunks = db.scalars(select(SourceChunk).where(SourceChunk.document_id == document.id)).all()
    valid = invalid = duplicates = 0
    seen = set()
    for row in chunks:
        try:
            chunk = chunk_from_db(row)
            valid += 1
            if chunk.content_sha256 in seen: duplicates += 1
            seen.add(chunk.content_sha256)
        except (ValueError, TypeError):
            invalid += 1
    # One complete index is required: do not combine partial model revisions.
    indices = db.execute(select(ChunkEmbedding.index_key, func.count()).join(
        SourceChunk, SourceChunk.id == ChunkEmbedding.chunk_id).where(SourceChunk.document_id == document.id)
        .group_by(ChunkEmbedding.index_key)).all()
    embedded = max((count for _key, count in indices), default=0)
    v1 = Counter(db.scalars(select(LearningArtifact.validation_status).where(
        LearningArtifact.document_id == document.id,
        LearningArtifact.quality_json["source_revision_sha256"].as_string() == document.sha256)).all())
    v2 = Counter()
    for decision in db.scalars(select(AIGenerationRunV2.validation_json).join(AIJobV2,
            AIJobV2.id == AIGenerationRunV2.job_id).where(AIJobV2.document_id == document.id,
            AIJobV2.owner_id == document.owner_id, AIJobV2.status == "completed",
            AIJobV2.request_json["document_sha256"].as_string() == document.sha256)):
        v2.update(status for status in decision.get("statuses", []) if status in {"accepted", "rejected", "needs_review"})
    pdf_job = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == document.id)
                        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc()).limit(1))
    complete = document.status in {"processed", "needs_ocr"}
    observations = [page_observation(page) for page in pages]
    warning_counts = Counter(code for page in observations for code in page["warnings"])
    gate = v1 + v2
    read_incomplete = any(page.needs_ocr for page in pages) or len(pages) < (document.page_count or len(pages))
    state_id = db.scalar(select(DocumentAIState.id).where(DocumentAIState.document_id == document.id,
        DocumentAIState.document_hash == document.sha256, DocumentAIState.status == "ready")
        .order_by(DocumentAIState.created_at.desc(), DocumentAIState.id.desc()).limit(1))
    units = db.scalar(select(func.count()).select_from(KnowledgeUnitV2).where(KnowledgeUnitV2.state_id == state_id)) if state_id else 0
    return {"report_version": "document-observations-v1", "document_id": document.id,
        "source_revision": document.sha256, "page_count": document.page_count,
        "stored_pages": len(pages), "chunk_count": len(chunks), "valid_chunks": valid,
        "invalid_chunks": invalid, "duplicate_chunks": duplicates, "embedded_chunks": embedded,
        "knowledge_units": units,
        "quality": {"accepted": gate["accepted"], "rejected": gate["rejected"],
                    "needs_review": gate["needs_review"], "v1_artifacts": dict(v1), "v2_decisions": dict(v2)},
        "warning_counts": dict(warning_counts), "pages": observations,
        "stages": [
            {"id": "read", "state": "partial" if pages and read_incomplete else "done" if pages else "running" if pdf_job and pdf_job.status == "running" else "pending"},
            {"id": "clean", "state": "done" if complete and pages and all(p.cleaned_text is not None for p in pages) else "pending"},
            {"id": "chunk", "state": "done" if complete and chunks else "pending"},
            {"id": "embed", "state": "done" if chunks and embedded == len(chunks) else "partial" if embedded else "pending"},
            {"id": "quality", "state": "done" if sum(gate.values()) else "pending"}],
        "limitations": ["Character integrity is not OCR or semantic accuracy.",
                         "Chunk validity is not artifact Quality Gate acceptance.",
                         "Missing confidence remains unmeasured."]}
