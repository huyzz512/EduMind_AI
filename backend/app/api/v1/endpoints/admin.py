"""Example admin-only endpoint; no public admin signup."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, HTTPException
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.models import AIJobV2, Document, DocumentPage, ProcessingJob, SourceChunk, User
from app.db.session import get_db
from app.core.config import Settings, get_settings
from app.services.ai_usage_report import build_report
from app.services.v2_jobs import manual_retry
from app.services.v2_wakeup import publish_wakeup
from app.services.storage import document_path
from app.db.models import ContentReview
from app.schemas.content_review import ReviewDecision
from app.services.content_review import public_review, moderation_context, moderate

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/content-reviews")
def pending_reviews(_admin: Annotated[User, Depends(require_admin)],
                    db: Annotated[Session, Depends(get_db)],
                    limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[dict]:
    rows = db.scalars(select(ContentReview).where(ContentReview.status == "pending")
        .order_by(ContentReview.created_at, ContentReview.id).limit(limit)).all()
    return [public_review(row) for row in rows]


@router.get("/content-reviews/{review_id}")
def review_context(review_id: str, _admin: Annotated[User, Depends(require_admin)],
                    db: Annotated[Session, Depends(get_db)]) -> dict:
    result = moderation_context(db, review_id)
    row = db.get(ContentReview, review_id)
    return {**result, "can_moderate": row.reporter_id != _admin.id}


@router.post("/content-reviews/{review_id}/decision")
def review_decision(review_id: str, data: ReviewDecision, admin: Annotated[User, Depends(require_admin)],
                    db: Annotated[Session, Depends(get_db)]) -> dict:
    return moderate(db, admin, review_id, data)


@router.get("/jobs/failed")
def failed_jobs(_admin: Annotated[User, Depends(require_admin)],
                db: Annotated[Session, Depends(get_db)],
                limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[dict]:
    out = []
    for kind, model in (("pdf", ProcessingJob), ("v2", AIJobV2)):
        for job in db.scalars(select(model).where(model.status == "failed")
                              .order_by(model.created_at.desc(), model.id).limit(limit)).all():
            out.append({"id": job.id, "kind": kind, "document_id": job.document_id,
                        "status": job.status, "created_at": job.created_at,
                        "attempts": job.attempt_count if kind == "pdf" else job.attempts})
    return sorted(out, key=lambda job: job["created_at"], reverse=True)[:limit]


@router.post("/jobs/{kind}/{job_id}/requeue")
def requeue_job(kind: str, job_id: str, _admin: Annotated[User, Depends(require_admin)],
                db: Annotated[Session, Depends(get_db)],
                settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    model = {"pdf": ProcessingJob, "v2": AIJobV2}.get(kind)
    job = db.get(model, job_id) if model else None
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    document = db.get(Document, job.document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    owner = db.scalar(select(User).where(User.id == document.owner_id).with_for_update()
                      .execution_options(populate_existing=True))
    job = db.scalar(select(model).where(model.id == job_id).with_for_update()
                    .execution_options(populate_existing=True))
    if job is None or owner is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not owner.is_active:
        raise HTTPException(status_code=409, detail="Document owner is inactive")
    if job.status == "queued":
        return {"id": job.id, "status": "queued", "requeued": False}
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed jobs can be requeued")
    if kind == "v2":
        paid = job.job_type in {"knowledge_prepare", "learning_generate"}
        if (not settings.ai_pipeline_v2_enabled or not settings.ai_v2_queue_enabled
                or (job.job_type == "knowledge_prepare" and not settings.ai_v2_preparation_enabled)
                or (job.job_type == "learning_generate" and not settings.ai_v2_generation_enabled)
                or (paid and not job.request_json.get("allow_external_processing"))
                or job.request_json.get("document_sha256") != document.sha256):
            raise HTTPException(status_code=409, detail="Job consent, revision or queue is unavailable")
        active = db.scalar(select(func.count()).select_from(AIJobV2).where(
            AIJobV2.owner_id == owner.id, AIJobV2.status.in_(("queued", "running"))))
        if active >= settings.ai_v2_max_active_jobs:
            raise HTTPException(status_code=429, detail="Owner active job limit reached")
        try:
            job = manual_retry(db, job)
        except ValueError:
            raise HTTPException(status_code=409, detail="Job retry limit reached") from None
        publish_wakeup(settings.ai_v2_redis_url)
    else:
        retries = job.diagnostics.get("manual_retry_count", 0)
        path = document_path(settings, owner_id=document.owner_id, document_id=document.id)
        has_pages = db.scalar(select(DocumentPage.id).where(DocumentPage.document_id == document.id).limit(1))
        has_chunks = db.scalar(select(SourceChunk.id).where(SourceChunk.document_id == document.id).limit(1))
        active = db.scalar(select(ProcessingJob.id).where(ProcessingJob.document_id == document.id,
            ProcessingJob.status.in_(("queued", "running"))).limit(1))
        if retries >= 2 or has_pages or has_chunks or active or not path.is_file():
            raise HTTPException(status_code=409, detail="PDF job is not eligible for retry")
        job.status, job.stage, job.attempt_count = "queued", "pending", 0
        job.lease_token = job.lease_until = job.finished_at = job.started_at = None
        job.error_code = job.error_message = None
        job.next_attempt_at = datetime.now(timezone.utc)
        job.diagnostics = {"manual_retry_count": retries + 1}
        document.status = "uploaded"
        db.commit()
    return {"id": job.id, "status": job.status, "requeued": True}


@router.get("/overview")
def overview(
    _admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, int]:
    # Demonstrate role protection; later expand dashboard separately.
    return {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "documents": db.scalar(select(func.count()).select_from(Document)) or 0,
    }


@router.get("/ai-usage")
def ai_usage(_admin: Annotated[User, Depends(require_admin)],
             db: Annotated[Session, Depends(get_db)],
             settings: Annotated[Settings, Depends(get_settings)],
             days: Annotated[int, Query(ge=1, le=90)] = 7) -> dict:
    # Aggregates only: no prompts, private answer keys, user identifiers or raw traces.
    return build_report(db, days=days, prices=settings.ai_usage_prices_usd)
