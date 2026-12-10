"""Persist physical provider-call events without any PDF text, prompts, keys or answers."""
from contextlib import contextmanager
from contextvars import ContextVar
import logging
from uuid import uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AIProviderCall
from edumind_ai_core.providers.telemetry import ProviderCallEvent, observe_provider_calls

_cache_recorder = ContextVar("backend_cache_recorder", default=None)


def task_type(task: str) -> str:
    if task in {"knowledge_extract", "v2_extraction"}:
        return "extraction"
    return task.removeprefix("content_generate:").removeprefix("v2_")


def record_cache_hit(task: str) -> None:
    recorder = _cache_recorder.get()
    if recorder:
        # No physical provider request occurred; report it separately from costs.
        try:
            recorder(ProviderCallEvent(operation="generate", task=task, model="application-cache",
                                      latency_ms=0, status="succeeded"), cache_hit=True)
        except Exception:
            logging.getLogger(__name__).warning("cache_usage_recording_failed")


@contextmanager
def usage_scope(session_factory, *, owner_id: str, document_id: str | None,
                origin: str, job_id: str | None = None, trace_id: str | None = None,
                job_attempt: int | None = None):
    trace = trace_id or uuid4().hex

    def record(event: ProviderCallEvent, *, cache_hit: bool = False):
        # Use an independent transaction: rejected candidates and failed jobs
        # still incurred these calls. An event ID prevents accidental duplication.
        values = event.model_dump()
        values["id"] = values.pop("call_id")
        with session_factory() as audit:
            audit.add(AIProviderCall(**values, trace_id=trace, owner_id=owner_id,
                document_id=document_id, job_id=job_id, origin=origin, job_attempt=job_attempt,
                task_type=task_type(event.task), cache_hit=cache_hit))
            audit.commit()

    marker = _cache_recorder.set(record)
    try:
        with observe_provider_calls(record):
            yield
    finally:
        _cache_recorder.reset(marker)


def request_usage_scope(db: Session, *, owner_id: str, document_id: str | None,
                        origin: str, trace_id: str | None = None):
    return usage_scope(sessionmaker(bind=db.get_bind(), expire_on_commit=False),
        owner_id=owner_id, document_id=document_id, origin=origin, trace_id=trace_id)
