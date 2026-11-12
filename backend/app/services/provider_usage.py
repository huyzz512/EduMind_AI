"""Persist physical provider-call events without any PDF text, prompts, keys or answers."""
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AIProviderCall
from edumind_ai_core.providers.telemetry import ProviderCallEvent, observe_provider_calls


@contextmanager
def usage_scope(session_factory, *, owner_id: str, document_id: str | None,
                origin: str, job_id: str | None = None, trace_id: str | None = None,
                job_attempt: int | None = None):
    trace = trace_id or uuid4().hex

    def record(event: ProviderCallEvent):
        # Use an independent transaction: rejected candidates and failed jobs
        # still incurred these calls. An event ID prevents accidental duplication.
        values = event.model_dump()
        values["id"] = values.pop("call_id")
        with session_factory() as audit:
            audit.add(AIProviderCall(**values, trace_id=trace, owner_id=owner_id,
                document_id=document_id, job_id=job_id, origin=origin, job_attempt=job_attempt))
            audit.commit()

    with observe_provider_calls(record):
        yield


def request_usage_scope(db: Session, *, owner_id: str, document_id: str | None,
                        origin: str, trace_id: str | None = None):
    return usage_scope(sessionmaker(bind=db.get_bind(), expire_on_commit=False),
        owner_id=owner_id, document_id=document_id, origin=origin, trace_id=trace_id)
