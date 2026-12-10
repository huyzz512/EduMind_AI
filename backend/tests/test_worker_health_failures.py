"""Worker startup/shutdown never disclose database exceptions or leave a stale probe."""
from unittest.mock import patch

import pytest
from sqlalchemy.exc import OperationalError

from app.workers.health import WorkerPulse


def broken_session():
    raise OperationalError("postgresql://private-credentials", {}, Exception("private-driver-body"))


def test_failed_startup_clears_probe_and_exits_without_logging_credentials(tmp_path, caplog):
    probe = tmp_path / "heartbeat"
    probe.write_text("old-process")
    with patch("app.workers.health.heartbeat_path", return_value=probe):
        worker = WorkerPulse(broken_session, "v2")
        with pytest.raises(SystemExit) as caught:
            worker.__enter__()
    assert caught.value.code == 1
    assert not worker.thread.is_alive()
    assert not probe.exists()
    assert "worker_startup_unavailable" in caplog.text
    assert "private-" not in caplog.text


def test_failed_shutdown_removes_probe_without_masking_original_error(tmp_path, caplog):
    probe = tmp_path / "heartbeat"
    probe.write_text("current-process")
    with patch("app.workers.health.heartbeat_path", return_value=probe):
        worker = WorkerPulse(broken_session, "pdf")
        # No real heartbeat thread or database is needed for this failure path.
        with patch.object(worker.thread, "join"):
            worker.__exit__(None, None, None)
    assert not probe.exists()
    assert "worker_shutdown_heartbeat_unavailable" in caplog.text
    assert "private-" not in caplog.text
