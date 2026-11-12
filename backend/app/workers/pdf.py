"""Independent, crash-recoverable PDF worker: python -m app.workers.pdf."""
import logging
import signal
import threading

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.pdf_jobs import claim_pdf
from app.services.pdf_processing import process_document_job
from app.workers.health import WorkerPulse

logger = logging.getLogger(__name__)


def execute_one(session_factory, settings) -> bool:
    with session_factory() as db:
        claim = claim_pdf(db, lease_seconds=settings.pdf_lease_seconds)
    if claim is None:
        return False
    job_id, token = claim
    return process_document_job(job_id, session_factory, settings, lease_token=token)


def main():
    logging.basicConfig(level=logging.INFO)
    settings, factory = get_settings(), get_session_factory()
    exiting = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: exiting.set())
    with WorkerPulse(factory, "pdf"):
        while not exiting.is_set():
            try:
                if execute_one(factory, settings):
                    continue
            except Exception:
                logger.error("pdf_worker_poll_failure")
            exiting.wait(settings.pdf_poll_seconds)


if __name__ == "__main__":
    main()
