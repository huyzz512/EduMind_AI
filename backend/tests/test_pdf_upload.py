"""Integration-style tests: real PDFPipeline, private tmp files, in-memory SQLite.
No connection is made to the user's PostgreSQL; no Google/Gemini call is used.
"""
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Document, DocumentPage, ProcessingJob, SourceChunk, User
from app.db.session import get_db, get_session_factory
from app.main import app


@pytest.fixture
def environment(tmp_path: Path):
    engine = create_engine("sqlite+pysqlite:///:memory:",
                           connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    settings = Settings(_env_file=None,
                        jwt_secret_key="a-test-key-long-enough-to-sign-tokens-1234567890",
                        database_url="sqlite+pysqlite:///:memory:",
                        upload_dir=tmp_path / "private_uploads",
                        max_upload_bytes=1024 * 1024)
    with sessions() as db:
        alice = User(email="alice@example.com", full_name="Alice",
                     password_hash=hash_password("test_password_123"))
        bob = User(email="bob@example.com", full_name="Bob",
                   password_hash=hash_password("test_password_123"))
        db.add_all([alice, bob]); db.commit()
        alice_id, bob_id = alice.id, bob.id

    def override_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_factory] = lambda: sessions
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            yield client, sessions, settings, {
                "alice": {"Authorization": f"Bearer {create_access_token(alice_id, settings)}"},
                "bob": {"Authorization": f"Bearer {create_access_token(bob_id, settings)}"},
            }
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def pdf_bytes(text="Mang may tinh: TCP/IP, Router, Switch.", *, blank=False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    if not blank:
        page.insert_text((50, 70), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def upload(client: TestClient, headers: dict, content: bytes, filename="baigiang.pdf"):
    return client.post("/api/v1/documents/upload", headers=headers,
                       files={"file": (filename, content, "application/pdf")})


def test_real_pdf_creates_pages_chunks_and_provenance(environment):
    client, sessions, settings, tokens = environment
    response = upload(client, tokens["alice"], pdf_bytes())
    assert response.status_code == 202, response.text
    payload = response.json()
    assert not payload["duplicate"]
    assert payload["status"] == "queued"
    doc_id, job_id = payload["document_id"], payload["job_id"]
    job = client.get(f"/api/v1/documents/{doc_id}/jobs/{job_id}", headers=tokens["alice"])
    assert job.status_code == 200, job.text
    assert job.json()["status"] == "completed", job.json()
    document = client.get(f"/api/v1/documents/{doc_id}", headers=tokens["alice"]).json()
    assert document["status"] == "processed" and document["page_count"] == 1
    pages = client.get(f"/api/v1/documents/{doc_id}/pages", headers=tokens["alice"]).json()
    assert len(pages) == 1 and "Router" in pages[0]["raw_text"]
    chunks = client.get(f"/api/v1/documents/{doc_id}/chunks", headers=tokens["alice"]).json()
    assert len(chunks) >= 1
    assert chunks[0]["page_from"] == 1
    assert chunks[0]["source_block_ids"]
    assert chunks[0]["source_spans"]
    with sessions() as db:
        record = db.get(Document, doc_id)
        assert record.sha256 != "" and record.storage_ref.startswith("local:")
    assert (settings.upload_dir / record.owner_id / f"{doc_id}.pdf").exists()


def test_upload_duplicate_returns_existing_and_no_second_file(environment):
    client, sessions, settings, tokens = environment
    original = pdf_bytes()
    first = upload(client, tokens["alice"], original).json()
    second_resp = upload(client, tokens["alice"], original)
    assert second_resp.status_code == 202, second_resp.text
    second = second_resp.json()
    assert second["duplicate"] is True
    assert first["document_id"] == second["document_id"]
    with sessions() as db:
        assert len(db.scalars(select(Document)).all()) == 1
        assert len(db.scalars(select(ProcessingJob)).all()) == 1
    assert len(list(settings.upload_dir.rglob("*.pdf"))) == 1


def test_auth_and_cross_user_access(environment):
    client, sessions, settings, tokens = environment
    assert upload(client, {}, pdf_bytes()).status_code == 401
    response = upload(client, tokens["alice"], pdf_bytes())
    doc_id, job_id = response.json()["document_id"], response.json()["job_id"]
    for suffix in [f"/{doc_id}", f"/{doc_id}/pages", f"/{doc_id}/chunks",
                   f"/{doc_id}/jobs/{job_id}"]:
        assert client.get("/api/v1/documents" + suffix, headers=tokens["bob"]).status_code == 404
    assert client.get("/api/v1/documents", headers=tokens["bob"]).json() == []


def test_oversize_does_not_save_db_or_file(environment):
    client, sessions, settings, tokens = environment
    response = upload(client, tokens["alice"], b"%PDF-1.4\n" + b"a" * (settings.max_upload_bytes + 1))
    assert response.status_code == 413, response.text
    with sessions() as db:
        assert db.scalars(select(Document)).all() == []
    assert not list(settings.upload_dir.rglob("*.upload"))
    assert not list(settings.upload_dir.rglob("*.pdf"))


def test_rejects_non_pdf_and_bad_name(environment):
    client, sessions, settings, tokens = environment
    assert upload(client, tokens["alice"], b"hello there").status_code == 415
    assert upload(client, tokens["alice"], pdf_bytes(), filename="evil.exe").status_code == 400
    with sessions() as db:
        assert db.scalars(select(Document)).all() == []
    assert not list(settings.upload_dir.rglob("*.upload"))


def test_corrupt_pdf_reports_failed_job_without_raw_content(environment):
    client, sessions, settings, tokens = environment
    response = upload(client, tokens["alice"], b"%PDF-1.4\nbroken PDF")
    assert response.status_code == 202, response.text
    doc_id, job_id = response.json()["document_id"], response.json()["job_id"]
    job = client.get(f"/api/v1/documents/{doc_id}/jobs/{job_id}", headers=tokens["alice"]).json()
    assert job["status"] == "failed", job
    assert job["error_code"] in {"invalid_pdf", "processing_error"}
    assert "broken PDF" not in (job["error_message"] or "")
    with sessions() as db:
        assert db.scalars(select(DocumentPage)).all() == []
        assert db.scalars(select(SourceChunk)).all() == []


def test_blank_page_requires_ocr_not_falsely_processed(environment):
    client, sessions, settings, tokens = environment
    resp = upload(client, tokens["alice"], pdf_bytes(blank=True))
    doc_id, job_id = resp.json()["document_id"], resp.json()["job_id"]
    job = client.get(f"/api/v1/documents/{doc_id}/jobs/{job_id}", headers=tokens["alice"]).json()
    assert job["status"] == "needs_ocr", job
    pages = client.get(f"/api/v1/documents/{doc_id}/pages", headers=tokens["alice"]).json()
    assert pages[0]["needs_ocr"] is True
    assert client.get(f"/api/v1/documents/{doc_id}/chunks", headers=tokens["alice"]).json() == []


def test_windows_style_filename_is_not_used_as_disk_path(environment):
    client, sessions, settings, tokens = environment
    resp = upload(client, tokens["alice"], pdf_bytes(), filename="C:\\uploads\\lecture.pdf")
    assert resp.status_code == 202, resp.text
    doc_id = resp.json()["document_id"]
    doc = client.get(f"/api/v1/documents/{doc_id}", headers=tokens["alice"]).json()
    assert doc["original_filename"] == "lecture.pdf"
    assert len(list(settings.upload_dir.rglob("*.pdf"))) == 1


def test_original_pdf_preview_requires_document_owner(environment):
    client, _sessions, _settings, tokens = environment
    content = pdf_bytes("Secure document reader")
    doc_id = upload(client, tokens["alice"], content).json()["document_id"]
    path = f"/api/v1/documents/{doc_id}/file"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=tokens["bob"]).status_code == 404
    response = client.get(path, headers=tokens["alice"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert "no-store" in response.headers["cache-control"]
    assert response.content == content


def queued_upload(environment):
    client, sessions, settings, tokens = environment
    worker_settings = settings.model_copy(update={'pdf_background_tasks_enabled': False})
    app.dependency_overrides[get_settings] = lambda: worker_settings
    response = upload(client, tokens['alice'], pdf_bytes())
    assert response.status_code == 202, response.text
    return response.json(), worker_settings


def test_pdf_worker_processes_upload_without_http_background_task(environment):
    from app.workers.pdf import execute_one
    client, sessions, _settings, tokens = environment
    payload, settings = queued_upload(environment)
    with sessions() as db:
        assert db.get(ProcessingJob, payload['job_id']).status == 'queued'
        assert not db.scalars(select(DocumentPage)).all()
    assert execute_one(sessions, settings)
    assert not execute_one(sessions, settings)
    job = client.get(f"/api/v1/documents/{payload['document_id']}/jobs/{payload['job_id']}",
                     headers=tokens['alice']).json()
    assert job['status'] == 'completed'
    assert job['attempt_count'] == 1


def test_pdf_crash_recovery_fences_previous_worker(environment):
    from app.services.pdf_jobs import claim_pdf, heartbeat_pdf
    from app.services.pdf_processing import process_document_job
    _client, sessions, _settings, _tokens = environment
    payload, settings = queued_upload(environment)
    with sessions() as db:
        first = claim_pdf(db, lease_seconds=60)
        job = db.get(ProcessingJob, payload['job_id'])
        job.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        second = claim_pdf(db, lease_seconds=60)
        assert first[1] != second[1]
        assert not heartbeat_pdf(db, *first, lease_seconds=60)
    with patch('app.services.pdf_processing.PDFPipeline.run', side_effect=AssertionError('stale worker parsed')):
        assert not process_document_job(first[0], sessions, settings, lease_token=first[1])
    assert process_document_job(second[0], sessions, settings, lease_token=second[1])
    with sessions() as db:
        assert db.get(ProcessingJob, first[0]).status == 'completed'
        assert len(db.scalars(select(DocumentPage)).all()) == 1
        assert db.get(ProcessingJob, first[0]).lease_token is None


def test_pdf_lease_lost_during_parsing_cannot_publish_pages(environment):
    from app.services.pdf_jobs import claim_pdf
    from app.services.pdf_processing import process_document_job, PDFPipeline
    _client, sessions, _settings, _tokens = environment
    payload, settings = queued_upload(environment)
    real_run = PDFPipeline.run

    def lose_lease(self, *args, **kwargs):
        result = real_run(self, *args, **kwargs)
        with sessions() as db:
            db.get(ProcessingJob, payload['job_id']).lease_token = 'replacement-token'
            db.commit()
        return result

    with sessions() as db:
        jobid, token = claim_pdf(db, lease_seconds=60)
    with patch('app.services.pdf_processing.PDFPipeline.run', lose_lease):
        assert process_document_job(jobid, sessions, settings, lease_token=token)
    with sessions() as db:
        assert not db.scalars(select(DocumentPage)).all()
        assert not db.scalars(select(SourceChunk)).all()
        assert db.get(ProcessingJob, jobid).status == 'running'


def test_pdf_transient_storage_error_retries_then_completes(environment):
    from app.workers.pdf import execute_one
    _client, sessions, _settings, _tokens = environment
    payload, settings = queued_upload(environment)
    with patch('app.services.pdf_processing.PDFPipeline.run', side_effect=OSError('private storage detail')):
        assert execute_one(sessions, settings)
    with sessions() as db:
        job = db.get(ProcessingJob, payload['job_id'])
        assert job.status == 'queued' and job.stage == 'retry_scheduled'
        assert 'private storage detail' not in job.error_message
        assert job.lease_token is None
        job.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert execute_one(sessions, settings)
    with sessions() as db:
        job = db.get(ProcessingJob, payload['job_id'])
        assert job.status == 'completed' and job.attempt_count == 2
        assert job.error_code is None
        assert len(db.scalars(select(DocumentPage)).all()) == 1


def test_pdf_recovery_is_bounded_and_legacy_jobs_can_be_claimed(environment):
    from app.services.pdf_jobs import claim_pdf
    _client, sessions, _settings, _tokens = environment
    payload, _settings = queued_upload(environment)
    with sessions() as db:
        job = db.get(ProcessingJob, payload['job_id'])
        job.status = 'running'
        job.lease_until = None  # Job left running before lease support was deployed.
        db.commit()
        assert claim_pdf(db, lease_seconds=60)
        job = db.get(ProcessingJob, payload['job_id'])
        job.attempt_count = job.max_attempts
        job.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        assert claim_pdf(db, lease_seconds=60) is None
        assert db.get(ProcessingJob, payload['job_id']).status == 'failed'
        assert db.get(Document, payload['document_id']).status == 'failed'


def test_worker_readiness_requires_a_recent_heartbeat(environment, tmp_path):
    from app.db.models import WorkerHeartbeat
    from app.workers.health import WorkerPulse, worker_active
    _client, sessions, _settings, _tokens = environment
    with sessions() as db:
        assert not worker_active(db, 'v2')
        db.add(WorkerHeartbeat(id='old-worker', kind='v2',
            last_seen_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
        assert not worker_active(db, 'v2')
    path = tmp_path / 'worker.heartbeat'
    with patch('app.workers.health.heartbeat_path', return_value=path):
        with WorkerPulse(sessions, 'v2'):
            with sessions() as db:
                assert worker_active(db, 'v2')
                assert not worker_active(db, 'pdf')
            assert path.is_file()
        assert not path.exists()
    with sessions() as db:
        assert not worker_active(db, 'v2')
