"""Worker heartbeats for Docker healthchecks and authenticated status APIs."""
from datetime import timedelta
import logging
from pathlib import Path
import sys
import tempfile
import threading
import time
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import WorkerHeartbeat
from app.services.v2_jobs import now

logger = logging.getLogger(__name__)
MAX_AGE_SECONDS = 30


def heartbeat_path(kind: str) -> Path:
    return Path(tempfile.gettempdir()) / f"edumind-{kind}-worker.heartbeat"


def worker_active(db, kind: str) -> bool:
    return db.scalar(select(WorkerHeartbeat.id).where(
        WorkerHeartbeat.kind == kind,
        WorkerHeartbeat.last_seen_at >= now() - timedelta(seconds=MAX_AGE_SECONDS)).limit(1)) is not None


class WorkerPulse:
    def __init__(self, session_factory, kind: str):
        self.factory, self.kind = session_factory, kind
        self.id = uuid4().hex
        self.path = heartbeat_path(kind)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name=f"{kind}-health", daemon=True)

    def _beat(self):
        with self.factory() as db:
            db.merge(WorkerHeartbeat(id=self.id, kind=self.kind, last_seen_at=now()))
            db.commit()
        # Update the local probe only after a successful database heartbeat.
        self.path.write_text(self.id, encoding="ascii")

    def _run(self):
        while not self.stop.wait(5):
            try:
                self._beat()
            except Exception:
                logger.warning("worker_heartbeat_unavailable")

    def __enter__(self):
        try:
            # A previous process's probe must not advertise a failed startup as healthy.
            self.path.unlink(missing_ok=True)
            with self.factory() as db:
                db.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.last_seen_at < now() - timedelta(days=1)))
                db.commit()
            self._beat()
        except (SQLAlchemyError, OSError):
            logger.error("worker_startup_unavailable")
            # SQLAlchemy/driver exceptions may contain connection credentials.
            # Let Docker restart an unhealthy worker without printing the exception.
            raise SystemExit(1) from None
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=2)
        try:
            with self.factory() as db:
                db.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.id == self.id))
                db.commit()
        except SQLAlchemyError:
            logger.warning("worker_shutdown_heartbeat_unavailable")
        finally:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                logger.warning("worker_shutdown_probe_unavailable")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"v2", "pdf"}:
        raise SystemExit(2)
    try:
        age = time.time() - heartbeat_path(sys.argv[1]).stat().st_mtime
        healthy = 0 <= age <= MAX_AGE_SECONDS
    except OSError:
        healthy = False
    raise SystemExit(0 if healthy else 1)


if __name__ == "__main__":
    main()
