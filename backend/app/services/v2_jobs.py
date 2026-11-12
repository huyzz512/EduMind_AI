"""DB-backed, owner-scoped orchestration for preflight, preparation and generation.

Never store PDF text, provider prompts, API keys or exception strings in job JSON.
Postgres SELECT .. FOR UPDATE SKIP LOCKED serializes workers; SQLite tests cover logic,
not production concurrency. Leases make crashed-worker jobs recoverable.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import secrets

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AIJobV2, Document, User

SUPPORTED_KINDS = frozenset({"document_preflight", "knowledge_prepare", "learning_generate"})
MAX_RETRY_REQUESTS = 2


class JobLimitExceeded(Exception):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_request_hash(owner_id: str, document_id: str, idempotency_key: str) -> str:
    value = json.dumps(["v2", owner_id, document_id, idempotency_key], separators=(",", ":"))
    return sha256(value.encode("utf-8")).hexdigest()


def enqueue(db: Session, document: Document, *, owner_id: str,
            kind: str, idempotency_key: str,
            allow_external_processing: bool = False,
            generation_request: dict | None = None,
            max_active_jobs: int = 8, daily_paid_job_limit: int = 100) -> tuple[AIJobV2, bool]:
    if kind not in SUPPORTED_KINDS:
        raise ValueError("unsupported_job_type")
    if kind in {"knowledge_prepare", "learning_generate"} and not allow_external_processing:
        raise ValueError("external_processing_not_authorized")
    if (kind == "learning_generate") != (generation_request is not None):
        raise ValueError("generation_request_required_or_not_applicable")
    # Idempotency-Key identifies an identical request, not merely one document.
    expected_request = {"document_sha256": document.sha256, "job_schema": "2.0.0",
                        **({"allow_external_processing": True} if kind in {"knowledge_prepare", "learning_generate"} else {}),
                        **({"generation": generation_request} if generation_request is not None else {})}
    request_hash = new_request_hash(owner_id, document.id, idempotency_key)
    # Serialize submissions per owner, including different documents/keys.
    # Check idempotency under this lock so a replay still works at the quota.
    owner = db.scalar(select(User.id).where(User.id == owner_id).with_for_update())
    if owner is None or document.owner_id != owner_id:
        raise ValueError("unauthorized_job_scope")
    existing = db.scalar(select(AIJobV2).where(AIJobV2.owner_id == owner_id,
        AIJobV2.document_id == document.id, AIJobV2.request_hash == request_hash))
    if existing is not None:
        if existing.job_type != kind or existing.request_json != expected_request:
            raise ValueError("idempotency_conflict")
        return existing, False
    active = db.scalar(select(func.count()).select_from(AIJobV2).where(
        AIJobV2.owner_id == owner_id, AIJobV2.status.in_(("queued", "running"))))
    paid = db.scalar(select(func.count()).select_from(AIJobV2).where(
        AIJobV2.owner_id == owner_id, AIJobV2.job_type.in_(("knowledge_prepare", "learning_generate")),
        AIJobV2.created_at >= now() - timedelta(days=1)))
    if active >= max_active_jobs or (kind != "document_preflight" and paid >= daily_paid_job_limit):
        raise JobLimitExceeded()
    job = AIJobV2(owner_id=owner_id, document_id=document.id, request_hash=request_hash,
                  job_type=kind, status="queued", current_stage="pending", progress_percent=0,
                  attempts=0, max_attempts=3, retry_count=0, cancel_requested=False,
                  request_json=expected_request,
                  result_json={}, error_json={}, next_attempt_at=now())
    try:
        db.add(job)
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(select(AIJobV2).where(AIJobV2.owner_id == owner_id,
            AIJobV2.document_id == document.id, AIJobV2.request_hash == request_hash))
        if duplicate is None:
            raise
        if duplicate.job_type != kind or duplicate.request_json != expected_request:
            raise ValueError("idempotency_conflict") from None
        return duplicate, False
    db.refresh(job)
    return job, True


def owned_job(db: Session, user_id: str, job_id: str, *, lock: bool = False) -> AIJobV2 | None:
    # Enforce owner of BOTH job and document in SQL, not from arbitrary client IDs.
    stmt = select(AIJobV2).join(Document, Document.id == AIJobV2.document_id).where(
        AIJobV2.id == job_id, AIJobV2.owner_id == user_id, Document.owner_id == user_id)
    if lock:
        stmt = stmt.with_for_update(of=AIJobV2)
    return db.scalar(stmt)


def request_cancel(db: Session, job: AIJobV2) -> AIJobV2:
    if job.status == "queued":
        job.status = "cancelled"
        job.current_stage = "cancelled"
        job.cancel_requested = True
    elif job.status == "running":
        job.cancel_requested = True
    db.commit()
    db.refresh(job)
    return job


def manual_retry(db: Session, job: AIJobV2) -> AIJobV2:
    if job.status != "failed" or job.retry_count >= MAX_RETRY_REQUESTS:
        raise ValueError("retry_not_allowed")
    job.retry_count += 1
    job.attempts = 0
    job.status = "queued"
    job.current_stage = "pending"
    job.progress_percent = 0
    job.error_json = {}
    job.result_json = {}
    job.next_attempt_at = now()
    job.lease_until = None
    job.lease_token = None
    job.cancel_requested = False
    db.commit()
    db.refresh(job)
    return job


def claim_next(db: Session, *, lease_seconds: int) -> tuple[str, str] | None:
    moment = now()
    # Handles both queued jobs and expired leases (crash recovery).
    stmt = (select(AIJobV2).where(or_(
        (AIJobV2.status == "queued") & (AIJobV2.next_attempt_at <= moment),
        (AIJobV2.status == "running") & (AIJobV2.lease_until <= moment),
    )).order_by(AIJobV2.created_at, AIJobV2.id).with_for_update(skip_locked=True).limit(1))
    job = db.scalar(stmt)
    if job is None:
        db.rollback()
        return None
    if job.cancel_requested:
        job.status = "cancelled"
        job.current_stage = "cancelled"
        job.lease_until = None
        job.lease_token = None
        db.commit()
        return None
    if job.attempts >= job.max_attempts:
        job.status = "failed"
        job.current_stage = "attempts_exhausted"
        job.error_json = {"code": "attempts_exhausted", "retryable": False,
                          "safe_detail": "Worker retry limit reached"}
        job.lease_until = None
        job.lease_token = None
        db.commit()
        return None
    token = secrets.token_hex(16)
    job.status = "running"
    job.attempts += 1
    job.current_stage = "document_integrity"
    job.progress_percent = max(job.progress_percent, 5)
    job.lease_token = token
    job.lease_until = moment + timedelta(seconds=lease_seconds)
    db.commit()
    return job.id, token


def heartbeat(db: Session, job_id: str, token: str, *, lease_seconds: int) -> bool:
    job = db.scalar(select(AIJobV2).where(AIJobV2.id == job_id,
        AIJobV2.status == "running", AIJobV2.lease_token == token,
        AIJobV2.lease_until > now()).with_for_update())
    if job is None:
        db.rollback()
        return False
    job.lease_until = now() + timedelta(seconds=lease_seconds)
    db.commit()
    return True


def update_stage(db: Session, job_id: str, token: str, *, stage: str, progress: int) -> bool:
    job = db.scalar(select(AIJobV2).where(
        AIJobV2.id == job_id, AIJobV2.status == "running", AIJobV2.lease_token == token,
        AIJobV2.lease_until > now(), AIJobV2.cancel_requested.is_(False))
        .with_for_update().execution_options(populate_existing=True))
    if job is None:
        db.rollback()
        return False
    job.current_stage, job.progress_percent = stage, max(job.progress_percent, progress)
    db.commit()
    return True


def defer(db: Session, job_id: str, token: str, *, seconds: float) -> str:
    """Yield a busy preparation identity without consuming a provider attempt."""
    job = db.scalar(select(AIJobV2).where(
        AIJobV2.id == job_id, AIJobV2.status == "running", AIJobV2.lease_token == token,
        AIJobV2.lease_until > now()).with_for_update().execution_options(populate_existing=True))
    if job is None:
        db.rollback()
        return "stale_lease"
    job.status = "cancelled" if job.cancel_requested else "queued"
    job.current_stage = "cancelled" if job.cancel_requested else "waiting_for_preparation"
    job.attempts = max(0, job.attempts - 1)
    job.next_attempt_at = now() + timedelta(seconds=seconds)
    job.lease_token = job.lease_until = None
    db.commit()
    return job.status


def finish(db: Session, job_id: str, token: str, *, result: dict | None = None,
           error_code: str | None = None, retryable: bool = False) -> str:
    job = db.scalar(select(AIJobV2).where(AIJobV2.id == job_id,
        AIJobV2.status == "running", AIJobV2.lease_token == token,
        AIJobV2.lease_until > now()).with_for_update().execution_options(populate_existing=True))
    if job is None:
        db.rollback()
        return "stale_lease"
    if job.cancel_requested:
        job.status, job.current_stage = "cancelled", "cancelled"
    elif error_code:
        # At most two automatic retries, followed by a terminal failed status.
        if retryable and job.attempts < job.max_attempts:
            job.status, job.current_stage = "queued", "retry_scheduled"
            # Exponential backoff plus jitter; no inline provider retries.
            seconds = min(120, 2 ** min(job.attempts, 6)) + secrets.randbelow(1000) / 1000
            job.next_attempt_at = now() + timedelta(seconds=seconds)
        else:
            job.status, job.current_stage = "failed", "failed"
        job.error_json = {"code": error_code, "retryable": retryable,
                          "safe_detail": "Job could not finish"}
    else:
        job.status, job.current_stage = "completed", "verified"
        job.progress_percent = 100
        job.result_json = result or {}
        job.error_json = {}
    job.lease_until = None
    job.lease_token = None
    db.commit()
    return job.status
