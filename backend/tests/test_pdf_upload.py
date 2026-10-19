"""Integration-style tests: real PDFPipeline, private tmp files, in-memory SQLite.
No connection is made to the user's PostgreSQL; no Google/Gemini call is used.
"""
from pathlib import Path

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
