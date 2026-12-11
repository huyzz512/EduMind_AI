"""Human proposals and versioned verified notes. Never rewrites AI answers or BKT."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db.models import ContentReview, Document, LearningArtifact, QuizItem, QuizSession
from app.services.quality_review import verified_review_sources
from edumind_ai_core.evaluation.gold import HumanEvaluationRecord


def revision(document, artifact):
    data = {"document": document.sha256, "artifact": artifact.id, "candidate": artifact.candidate_json}
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def resolve_target(db, user_id, document_id, target_type, target_id, *, lock=False):
    stmt = select(Document).where(Document.id == document_id, Document.owner_id == user_id)
    if lock: stmt = stmt.with_for_update()
    document = db.scalar(stmt)
    if document is None: raise HTTPException(404, "Không tìm thấy tài liệu hoặc bạn không có quyền truy cập.")
    artifact_id = target_id
    if target_type == "quiz_item":
        artifact_id = db.scalar(select(QuizItem.source_artifact_id).join(QuizSession,
            QuizSession.id == QuizItem.session_id).where(QuizItem.id == target_id,
            QuizSession.owner_id == user_id, QuizSession.document_id == document_id))
    stmt = select(LearningArtifact).where(LearningArtifact.id == artifact_id,
        LearningArtifact.document_id == document_id,
        LearningArtifact.artifact_type == ("mcq" if target_type == "quiz_item" else "flashcard"))
    if lock: stmt = stmt.with_for_update().execution_options(populate_existing=True)
    artifact = db.scalar(stmt)
    if artifact is None: raise HTTPException(404, "Không tìm thấy câu hỏi hoặc thẻ ghi nhớ.")
    return document, artifact


def public_review(row, current_revision=None):
    return {"id": row.id, "reason": row.reason, "suggestion": row.suggestion, "status": row.status,
        "created_at": row.created_at, "reviewed_at": row.reviewed_at,
        "verified_note": row.verified_note, "published_version": row.published_version,
        "is_current": current_revision is None or row.target_revision == current_revision}


def to_human_evaluation_record(row, *, artifact_id, gold_record_id, prediction_sha256,
                               rubric_version, concept_ids=(), correctness="uncertain",
                               grounding="uncertain", annotation_status="draft",
                               annotator_ref=None, annotation_reviewed_at=None):
    """Map explicit annotations to Core, never infer artifact correctness from a note.

    Revision/owner/evidence checks belong to the export caller. A verified correction
    note alone remains a draft with uncertain labels until an operator supplies a rubric.
    """
    if annotation_status == "human_reviewed" and (
            row.status != "verified" or not row.reviewer_id or row.reviewer_id == row.reporter_id or row.reviewed_at is None
            or not annotator_ref or annotation_reviewed_at is None):
        raise ValueError("Human labels require a verified independent reviewer")
    reviewed_at = annotation_reviewed_at
    if reviewed_at is not None and reviewed_at.tzinfo is None:
        reviewed_at = reviewed_at.replace(tzinfo=timezone.utc)
    return HumanEvaluationRecord(artifact_id=artifact_id, gold_record_id=gold_record_id,
        prediction_sha256=prediction_sha256, correctness=correctness, grounding=grounding,
        annotation_status=annotation_status, rubric_version=rubric_version,
        concept_ids=tuple(concept_ids),
        # Stable private reference, not name/email. Never exported through public APIs.
        annotator_ref=annotator_ref,
        reviewed_at=reviewed_at if annotation_status == "human_reviewed" else None)


def review_history(db, document, artifact):
    current = revision(document, artifact)
    rows = db.scalars(select(ContentReview).where(ContentReview.artifact_id == artifact.id)
        .order_by(func.coalesce(ContentReview.reviewed_at, ContentReview.created_at).desc(), ContentReview.id.desc()).limit(100)).all()
    version = db.scalar(select(func.max(ContentReview.published_version)).where(
        ContentReview.artifact_id == artifact.id, ContentReview.target_revision == current,
        ContentReview.status == "verified")) or 0
    return {"target_revision": current, "version": f"1.{version}", "mode": artifact.mode,
        "verification": "verified_note" if version else "ai_generated",
        "history": [public_review(row, current) for row in rows]}


def propose(db, user_id, document_id, data):
    document, artifact = resolve_target(db, user_id, document_id, data.target_type, data.target_id, lock=True)
    current = revision(document, artifact)
    if current != data.expected_revision:
        raise HTTPException(409, "Học liệu hoặc nguồn đã thay đổi. Hãy mở lại biểu mẫu trước khi gửi.")
    existing = db.scalar(select(ContentReview).where(ContentReview.reporter_id == user_id,
        ContentReview.client_request_id == data.client_request_id))
    if existing:
        if (existing.artifact_id, existing.target_revision, existing.reason, existing.suggestion) != (
                artifact.id, current, data.reason, data.suggestion):
            raise HTTPException(409, "Mã gửi góp ý đã được sử dụng cho nội dung khác.")
        return review_history(db, document, artifact)
    pending = db.scalar(select(func.count()).select_from(ContentReview).where(
        ContentReview.artifact_id == artifact.id, ContentReview.reporter_id == user_id,
        ContentReview.status == "pending"))
    if pending >= 20: raise HTTPException(429, "Bạn đã có nhiều góp ý đang chờ duyệt cho học liệu này.")
    db.add(ContentReview(document_id=document_id, artifact_id=artifact.id, reporter_id=user_id,
        client_request_id=data.client_request_id, source_revision=document.sha256,
        target_revision=current, reason=data.reason, suggestion=data.suggestion))
    db.commit()
    return review_history(db, document, artifact)


def moderation_context(db, review_id):
    row = db.get(ContentReview, review_id)
    if row is None: raise HTTPException(404, "Không tìm thấy góp ý.")
    document = db.get(Document, row.document_id)
    artifact = db.get(LearningArtifact, row.artifact_id)
    sources = verified_review_sources(db, document, artifact)
    return {"review": public_review(row, revision(document, artifact)),
        "target_revision": revision(document, artifact), "document_id": document.id,
        "artifact_type": artifact.artifact_type, "payload": artifact.candidate_json.get("payload"),
        "sources": sources}


def moderate(db, reviewer, review_id, data):
    if reviewer.role != "admin":
        raise HTTPException(403, "Cần quyền người duyệt.")
    row = db.get(ContentReview, review_id)
    if row is None: raise HTTPException(404, "Không tìm thấy góp ý.")
    document = db.scalar(select(Document).where(Document.id == row.document_id).with_for_update())
    artifact = db.scalar(select(LearningArtifact).where(LearningArtifact.id == row.artifact_id).with_for_update())
    row = db.scalar(select(ContentReview).where(ContentReview.id == review_id).with_for_update()
                    .execution_options(populate_existing=True))
    current = revision(document, artifact)
    if reviewer.id == row.reporter_id:
        raise HTTPException(403, "Góp ý cần một người duyệt khác xác minh.")
    if data.expected_revision != current or row.target_revision != current or row.source_revision != document.sha256:
        raise HTTPException(409, "Nguồn hoặc học liệu đã thay đổi. Cần xác minh lại trên phiên bản mới.")
    if row.status != "pending":
        if row.status == data.decision and row.verified_note == data.note:
            return public_review(row, current)
        raise HTTPException(409, "Góp ý này đã có quyết định; lịch sử đã duyệt không thể ghi đè.")
    if data.decision == "verified":
        sources = verified_review_sources(db, document, artifact)
        if not sources:
            raise HTTPException(409, "Chưa có dẫn chứng hợp lệ để kiểm chứng ghi chú.")
        latest = db.scalar(select(func.max(ContentReview.published_version)).where(ContentReview.artifact_id == artifact.id)) or 0
        row.published_version = latest + 1
    row.status, row.verified_note = data.decision, data.note
    row.reviewer_id, row.reviewed_at = reviewer.id, datetime.now(timezone.utc)
    # A verified human note is a separate publication. AI candidate, answer key,
    # Quality Gate decision and historical BKT observations remain immutable.
    db.commit()
    return public_review(row, current)
