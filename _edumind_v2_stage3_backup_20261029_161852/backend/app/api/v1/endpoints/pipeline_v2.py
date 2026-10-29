"""V2 preview queue APIs; NEVER serve unverified/generated content."""
from typing import Annotated, Literal
import re
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import AIJobV2, Document, User
from app.db.session import get_db
from app.services.v2_jobs import enqueue, manual_retry, owned_job, request_cancel
from app.services.v2_wakeup import publish_wakeup

router = APIRouter(prefix="/pipeline-v2", tags=["AI Pipeline v2 (preview queue)"])

class JobSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_type: Literal["document_preflight"]


def public_job(job: AIJobV2) -> dict:
    # No prompts, evidence, provider outputs or unaccepted artifacts in response.
    return {"id": job.id, "document_id": job.document_id, "job_type": job.job_type,
            "status": job.status, "stage": job.current_stage,
            "progress_percent": job.progress_percent, "attempts": job.attempts,
            "retry_count": job.retry_count, "cancel_requested": job.cancel_requested,
            "error": job.error_json if job.status == "failed" else None,
            "result": job.result_json if job.status == "completed" else None}


def queue_enabled(settings: Settings) -> None:
    if not settings.ai_v2_queue_enabled:
        raise HTTPException(status_code=503, detail="V2 job preview is not enabled")


def owned_document(db: Session, user: User, document_id: str) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc

@router.get("/status")
def pipeline_v2_status(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {"available": False, "feature_flag_enabled": settings.ai_pipeline_v2_enabled,
            "queue_preview_enabled": settings.ai_v2_queue_enabled,
            "state": "integration_required", "serving": "v1",
            "missing": ["acl_scoped_retrieval", "v2_generation_worker", "gold_benchmark", "release_approval"]}

@router.get("/documents/{document_id}/status")
def document_pipeline_v2_status(document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    doc = owned_document(db, user, document_id)
    return {"document_id": doc.id, "document_hash": doc.sha256,
            "feature_flag_enabled": settings.ai_pipeline_v2_enabled,
            "queue_preview_enabled": settings.ai_v2_queue_enabled,
            "state": "preflight_preview_only", "serving": "v1"}

@router.post("/documents/{document_id}/jobs", status_code=202)
def submit_job(document_id: str, data: JobSubmit,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    queue_enabled(settings)
    doc = owned_document(db, user, document_id)
    if doc.status not in {"processed", "needs_ocr"}:
        raise HTTPException(status_code=409, detail="Document must be processed before v2 preflight")
    if not idempotency_key or not re.fullmatch(r"[A-Za-z0-9._-]{12,128}", idempotency_key):
        raise HTTPException(status_code=422, detail="Idempotency-Key must be 12-128 ASCII characters")
    try:
        job, created = enqueue(db, doc, owner_id=user.id,
                               kind=data.job_type, idempotency_key=idempotency_key)
    except ValueError:
        raise HTTPException(status_code=409, detail="Idempotency key conflict") from None
    if created:
        publish_wakeup(settings.ai_v2_redis_url)
    return {**public_job(job), "created": created}

@router.get("/documents/{document_id}/jobs")
def list_document_jobs(document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    owned_document(db, user, document_id)
    rows = db.scalars(select(AIJobV2).where(
        AIJobV2.document_id == document_id, AIJobV2.owner_id == user.id,
    ).order_by(AIJobV2.created_at.desc(), AIJobV2.id.desc()).limit(25)).all()
    return [public_job(job) for job in rows]

@router.get("/jobs/{job_id}")
def get_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]) -> dict:
    job = owned_job(db, user.id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(job)

@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    queue_enabled(settings)
    job = owned_job(db, user.id, job_id, lock=True)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(request_cancel(db, job))

@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    queue_enabled(settings)
    job = owned_job(db, user.id, job_id, lock=True)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        job = manual_retry(db, job)
    except ValueError:
        raise HTTPException(status_code=409, detail="Job not eligible for retry") from None
    publish_wakeup(settings.ai_v2_redis_url)
    return public_job(job)
