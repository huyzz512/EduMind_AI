"""Crash-recoverable PostgreSQL v2 preview worker. Run as separate process.

The worker executes document preflight, knowledge preparation and quality-gated
generation. Public endpoints still serve only artifacts marked accepted.
"""
from __future__ import annotations

import logging
import signal
import threading
from contextlib import ExitStack
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.db.models import AIJobV2, Document
from app.db.session import get_session_factory
from app.services.v2_jobs import claim_next, defer, finish, heartbeat, update_stage
from app.services.v2_preflight import PreflightFailure, verify_document
from app.services.v2_preparation import PreparationFailure, prepare_document
from app.services.v2_generation import GenerationFailure, generate_document
from app.services.v2_preparation_lock import PreparationBusy
from edumind_ai_core.contracts.errors import AICoreError
from app.services.v2_wakeup import make_subscriber
from app.workers.health import WorkerPulse
from app.services.provider_usage import usage_scope
from app.services.v2_qa import warm_qa_models

logger = logging.getLogger("edumind.v2.worker")


def execute_one(session_factory, settings: Settings) -> bool:
    with session_factory() as db:
        claim = claim_next(db, lease_seconds=settings.ai_v2_lease_seconds)
    if not claim:
        return False
    job_id, token = claim
    stop = threading.Event()

    def maintain_lease():
        while not stop.wait(max(5, settings.ai_v2_lease_seconds // 3)):
            try:
                with session_factory() as db:
                    if not heartbeat(db, job_id, token, lease_seconds=settings.ai_v2_lease_seconds):
                        return
            except Exception:
                logger.warning("v2_heartbeat_failed", extra={"job_id": job_id})

    thread = threading.Thread(target=maintain_lease, name="v2-lease", daemon=True)
    thread.start()
    try:
        with session_factory() as db:
            job = db.get(AIJobV2, job_id)
            document = db.get(Document, job.document_id) if job else None
            if not job or not document or document.owner_id != job.owner_id:
                raise PreflightFailure("document_not_found")
            # Never evaluate a changed document revision under an earlier job identity.
            if job.job_type not in {"document_preflight", "knowledge_prepare", "learning_generate"}:
                raise PreflightFailure("unsupported_job_type")
            result = verify_document(document, settings,
                                    expected_sha256=job.request_json.get("document_sha256", ""))
            if job.job_type in {"knowledge_prepare", "learning_generate"}:
                stage = "knowledge_preparation" if job.job_type == "knowledge_prepare" else "loading_sources"
                if not update_stage(db, job_id, token, stage=stage, progress=20):
                    raise PreflightFailure("job_cancelled_or_lease_lost")
            with usage_scope(session_factory, owner_id=job.owner_id, document_id=document.id,
                             job_id=job_id, origin=job.job_type, job_attempt=job.attempts):
                result = execute_ai_job(db, document, job, token, settings, result)
            # Results staged by generation and the completed job are one commit.
            state = finish(db, job_id, token, result=result)
    except PreparationBusy:
        with session_factory() as db:
            state = defer(db, job_id, token, seconds=settings.ai_v2_poll_seconds)
    except (PreflightFailure, PreparationFailure, GenerationFailure) as exc:
        with session_factory() as db:
            state = finish(db, job_id, token, error_code=exc.code, retryable=False)
    except AICoreError as exc:
        with session_factory() as db:
            state = finish(db, job_id, token, error_code=exc.error.code, retryable=exc.error.retryable)
    except ValidationError as exc:
        # Contract failures are expected rejection states, not worker crashes.
        # Never log provider output, Pydantic inputs or raw error messages.
        errors = exc.errors(include_input=False, include_url=False, include_context=False)
        code = ("generation_claim_links_invalid" if any(
            "Every claim must be used and every claim link must exist" in error.get("msg", "")
            for error in errors) else "ai_contract_validation_failed")
        logger.warning("v2_contract_validation_failed", extra={"error_code": code})
        with session_factory() as db:
            state = finish(db, job_id, token, error_code=code, retryable=False)
    except (OSError, TimeoutError):
        with session_factory() as db:
            state = finish(db, job_id, token, error_code="storage_temporarily_unavailable", retryable=True)
    except Exception:
        logger.error("v2_worker_internal_error")
        with session_factory() as db:
            state = finish(db, job_id, token, error_code="worker_internal_error", retryable=False)
    finally:
        stop.set()
        thread.join(timeout=2)
    logger.info("v2_job_finished job_id=%s status=%s", job_id, state)
    return True


def execute_ai_job(db, document, job, token, settings, preflight_result):
    if job.job_type == "knowledge_prepare":
        if not settings.ai_v2_preparation_enabled or not job.request_json.get("allow_external_processing"):
            raise PreparationFailure("external_processing_not_authorized")
        return prepare_document(db, document, settings,
            expected_sha256=job.request_json.get("document_sha256", ""),
            job_id=job.id, lease_token=token)
    if job.job_type == "learning_generate":
        return generate_document(db, document, settings,
            expected_sha256=job.request_json.get("document_sha256", ""),
            job_id=job.id, lease_token=token)
    return preflight_result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    if not settings.ai_v2_queue_enabled:
        logger.error("V2 preview worker is disabled; set AI_V2_QUEUE_ENABLED=true to opt in")
        raise SystemExit(2)
    factory = get_session_factory()
    subscriber = make_subscriber(settings.ai_v2_redis_url)
    exiting = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda _sig, _frame: exiting.set())
    logger.info("v2_worker_started (v2 preview generation opt-in, serving=v1)")
    with ExitStack() as stack:
        stack.enter_context(WorkerPulse(factory, "v2"))
        if settings.ai_v2_qa_enabled:
            try:
                warm_qa_models(settings)
                stack.enter_context(WorkerPulse(factory, "v2_qa"))
                logger.info("v2_qa_models_ready")
            except Exception:
                logger.error("v2_qa_models_unavailable; other preview jobs remain available")
        while not exiting.is_set():
            try:
                if execute_one(factory, settings):
                    continue
            except Exception:
                logger.error("v2_worker_poll_failure")
            if subscriber:
                try:
                    subscriber[1].get_message(timeout=settings.ai_v2_poll_seconds)
                    continue
                except Exception:
                    logger.warning("v2_redis_wakeup_failed_using_polling")
                    try:
                        subscriber[1].close()
                        subscriber[0].close()
                    except Exception:
                        pass
                    subscriber = None
            exiting.wait(settings.ai_v2_poll_seconds)
    if subscriber:
        subscriber[1].close()
        subscriber[0].close()
    logger.info("v2_worker_stopped")


if __name__ == "__main__":
    main()
