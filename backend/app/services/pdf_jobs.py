"""Durable PDF dispatch and fencing. PostgreSQL SKIP LOCKED coordinates workers."""
from datetime import timedelta
import secrets

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Document, ProcessingJob
from app.services.v2_jobs import now


def claim_pdf(db: Session, *, lease_seconds: int, job_id: str | None = None):
    moment = now()
    stmt = select(ProcessingJob).where(or_(
        (ProcessingJob.status == "queued") & (ProcessingJob.next_attempt_at <= moment),
        (ProcessingJob.status == "running") & or_(ProcessingJob.lease_until <= moment,
                                                  ProcessingJob.lease_until.is_(None)),
    ))
    if job_id is not None:
        stmt = stmt.where(ProcessingJob.id == job_id)
    job = db.scalar(stmt.order_by(ProcessingJob.created_at, ProcessingJob.id)
                    .with_for_update(skip_locked=True).limit(1))
    if job is None:
        db.rollback()
        return None
    document = db.get(Document, job.document_id)
    if document is None or job.attempt_count >= job.max_attempts:
        job.status = job.stage = "failed"
        job.error_code = "attempts_exhausted" if document else "document_not_found"
        job.error_message = "PDF processing could not finish"
        job.finished_at = moment
        job.lease_token = job.lease_until = None
        if document:
            document.status = "failed"
        db.commit()
        return None
    token = secrets.token_hex(16)
    job.status, job.stage = "running", "parsing"
    job.attempt_count += 1
    job.started_at, job.finished_at = moment, None
    job.error_code = job.error_message = None
    job.lease_token, job.lease_until = token, moment + timedelta(seconds=lease_seconds)
    document.status = "processing"
    db.commit()
    return job.id, token


def live_pdf_job(db: Session, job_id: str, token: str, *, lock: bool = False):
    stmt = select(ProcessingJob).where(
        ProcessingJob.id == job_id, ProcessingJob.status == "running",
        ProcessingJob.lease_token == token, ProcessingJob.lease_until > now())
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt.execution_options(populate_existing=True))


def heartbeat_pdf(db: Session, job_id: str, token: str, *, lease_seconds: int) -> bool:
    job = live_pdf_job(db, job_id, token, lock=True)
    if job is None:
        db.rollback()
        return False
    job.lease_until = now() + timedelta(seconds=lease_seconds)
    db.commit()
    return True
