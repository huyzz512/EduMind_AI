"""Stage 2: API ownership/idempotency and durable queue state-machine tests (offline)."""
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Document, User, AIJobV2
from app.db.session import get_db
from app.main import app
from app.services.v2_jobs import claim_next, enqueue, finish, heartbeat
from app.workers.v2 import execute_one


@pytest.fixture
def environment(tmp_path):
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_conn, _record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(_env_file=None, environment="test",
                        ai_v2_queue_enabled=True, ai_pipeline_v2_enabled=False,
                        ai_v2_redis_url=None, upload_dir=tmp_path,
                        jwt_secret_key="unit-test-secret-is-longer-than-32-bytes")
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    content = b"%PDF-1.4\nFake but signed PDF bytes for hash preflight\n%%EOF"
    with factory() as db:
        alice = User(email="alice@v2.test", full_name="Alice", password_hash=hash_password("mypassword123"))
        bob = User(email="bob@v2.test", full_name="Bob", password_hash=hash_password("mypassword123"))
        db.add_all([alice, bob]);db.flush()
        doc = Document(owner_id=alice.id, original_filename="book.pdf",
                       storage_ref="local:book", sha256=sha256(content).hexdigest(), status="processed")
        other = Document(owner_id=bob.id, original_filename="secret.pdf", storage_ref="local:secret",
                         sha256="b"*64, status="processed")
        db.add_all([doc,other]);db.flush()
        u1, u2, d1, d2=alice.id,bob.id,doc.id,other.id
        db.commit()
    path = tmp_path / u1 / f"{d1}.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    def override_db():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as c:
            a = {"Authorization": "Bearer " + create_access_token(u1, settings),
                 "Idempotency-Key": "abcdef0123456789"}
            b = {"Authorization": "Bearer " + create_access_token(u2, settings),
                 "Idempotency-Key": "abcdef0123456789"}
            yield c, factory, settings, a, b, d1, d2, path
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def post_job(client, doc, headers, kind="document_preflight"):
    return client.post(f"/api/v1/pipeline-v2/documents/{doc}/jobs", headers=headers,
                       json={"job_type": kind})


def test_queue_off_by_default_and_contract_status():
    settings = Settings(_env_file=None)
    assert settings.ai_v2_queue_enabled is False
    assert settings.ai_pipeline_v2_enabled is False


def test_submit_ownership_idempotency_and_input_validation(environment):
    c, factory, settings, a, b, doc, other, path = environment
    assert post_job(c,doc,{}).status_code == 401
    assert post_job(c,doc,b).status_code == 404
    assert post_job(c,other,a).status_code == 404
    assert post_job(c,doc,{"Authorization": a["Authorization"]}).status_code == 422
    assert post_job(c,doc,a,"summary").status_code == 422
    response = post_job(c,doc,a)
    assert response.status_code == 202, response.text
    result = response.json()
    assert result["created"] is True and result["status"] == "queued"
    history = c.get(f"/api/v1/pipeline-v2/documents/{doc}/jobs", headers=a)
    assert history.status_code == 200 and len(history.json()) == 1
    assert c.get(f"/api/v1/pipeline-v2/documents/{doc}/jobs", headers=b).status_code == 404
    duplicate = post_job(c,doc,a).json()
    assert duplicate["id"] == result["id"] and not duplicate["created"]
    assert c.get(f'/api/v1/pipeline-v2/jobs/{result["id"]}',headers=b).status_code==404
    assert c.get(f'/api/v1/pipeline-v2/jobs/{result["id"]}',headers=a).status_code==200
    with factory() as db:
        assert len(db.scalars(select(AIJobV2)).all()) == 1
        assert db.scalars(select(AIJobV2)).first().request_json == {
            "document_sha256": sha256(path.read_bytes()).hexdigest(), "job_schema": "2.0.0"}
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"ai_v2_queue_enabled":False})
    assert post_job(c,doc,a).status_code == 503
    assert c.get(f'/api/v1/pipeline-v2/jobs/{result["id"]}',headers=a).status_code == 200


def test_worker_completes_preflight_without_ai_or_source_text(environment):
    c, factory, settings, a, b, doc, _other, path = environment
    resp = post_job(c,doc,a)
    assert resp.status_code==202
    job_id=resp.json()["id"]
    assert execute_one(factory, settings)
    done = c.get(f"/api/v1/pipeline-v2/jobs/{job_id}", headers=a).json()
    assert done["status"] == "completed" and done["progress_percent"] == 100
    assert done["result"]["source_verified"]
    assert "Fake" not in repr(done)
    assert not execute_one(factory, settings)


def test_cancellation_before_and_during_worker(environment):
    c, factory, settings, a, b, doc, _other, path = environment
    job_id=post_job(c,doc,a).json()["id"]
    assert c.post(f"/api/v1/pipeline-v2/jobs/{job_id}/cancel",headers=b).status_code==404
    assert c.post(f"/api/v1/pipeline-v2/jobs/{job_id}/cancel",headers=a).json()["status"]=="cancelled"
    assert not execute_one(factory,settings)
    a2={**a, "Idempotency-Key":"another12345678"}
    second=post_job(c,doc,a2).json()["id"]
    with factory() as db:
        claim=claim_next(db,lease_seconds=60)
    assert claim and claim[0]==second
    assert c.post(f"/api/v1/pipeline-v2/jobs/{second}/cancel",headers=a).json()["cancel_requested"]
    with factory() as db:
        assert finish(db,*claim,result={"source_verified":True})=="cancelled"
    assert c.get(f"/api/v1/pipeline-v2/jobs/{second}",headers=a).json()["result"] is None


def test_stale_lease_cannot_overwrite_and_recovery_is_bounded(environment):
    c, factory, settings, a, _b, doc, _other, path = environment
    job_id=post_job(c,doc,a).json()["id"]
    with factory() as db:
        first=claim_next(db,lease_seconds=60)
    assert first is not None
    with factory() as db:
        j=db.get(AIJobV2,job_id)
        from datetime import timedelta, timezone, datetime
        j.lease_until=datetime.now(timezone.utc)-timedelta(seconds=2)
        db.commit()
    with factory() as db:
        second=claim_next(db,lease_seconds=60)
    assert second and first[0]==second[0] and first[1]!=second[1]
    with factory() as db:
        assert finish(db,*first,result={"leak":True}) == "stale_lease"
        assert heartbeat(db,*first,lease_seconds=60) is False
    with factory() as db:
        assert finish(db,*second,result={"source_verified":True})=="completed"
    with factory() as db:
        j=db.get(AIJobV2,job_id)
        assert j.attempts==2 and "leak" not in j.result_json


def test_preflight_hash_failure_and_manual_retry_cap(environment):
    c, factory, settings, a, _b, doc, _other, path = environment
    job_id=post_job(c,doc,a).json()["id"]
    path.write_bytes(b"%PDF-corrupted file")
    assert execute_one(factory,settings)
    result=c.get(f"/api/v1/pipeline-v2/jobs/{job_id}",headers=a).json()
    assert result["status"]=="failed"
    assert result["error"]["code"]=="document_hash_mismatch"
    for n in (1,2):
        resp=c.post(f"/api/v1/pipeline-v2/jobs/{job_id}/retry",headers=a)
        assert resp.status_code==200
        assert resp.json()["retry_count"]==n
        assert execute_one(factory,settings)
    assert c.post(f"/api/v1/pipeline-v2/jobs/{job_id}/retry",headers=a).status_code==409


def test_retryable_error_enqueues_backoff_without_leaking_errors(environment):
    c, factory, settings, a, _b, doc, _other, path = environment
    job_id=post_job(c,doc,a).json()["id"]
    with factory() as db:
        claim=claim_next(db,lease_seconds=60)
    with factory() as db:
        state=finish(db,*claim,error_code="storage_temporarily_unavailable",retryable=True)
        assert state=="queued"
        job=db.get(AIJobV2,job_id)
        assert job.attempts==1 and job.next_attempt_at is not None
        assert claim_next(db,lease_seconds=60) is None


def test_job_status_api_does_not_serve_v2_artifacts(environment):
    c,f,settings,a,b,doc,other,path=environment
    response=c.get('/api/v1/pipeline-v2/status')
    assert response.status_code==200
    assert response.json()['available'] is False
    assert response.json()['serving']=='v1'
    assert response.json()['queue_preview_enabled'] is True
