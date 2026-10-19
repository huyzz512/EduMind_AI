"""Step 10: read-only private dashboard tests on temporary in-memory SQLite.
These tests MUST NOT connect to PostgreSQL in backend/.env.
"""
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.core.config import Settings, get_settings
from app.core.security import hash_password, create_access_token
from app.db.base import Base
from app.db.models import User, Document
from app.db.models.quiz import QuizSession, LearnerMastery
from app.db.session import get_db
from app.main import app


@pytest.fixture
def dashboard_ctx():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def enable_fk(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(_env_file=None, environment="test", jwt_secret_key="dashboard-test-secret-123456789012345", database_url="sqlite+pysqlite:///:memory:")
    now = datetime(2026, 10, 16, 10, 0, tzinfo=timezone.utc)
    with Session(engine) as db:
        alice = User(email="dash-alice@example.org", full_name="Alice", password_hash=hash_password("StrongPass2026!"))
        bob = User(email="dash-bob@example.org", full_name="Bob", password_hash=hash_password("StrongPass2026!"))
        db.add_all([alice, bob]); db.flush()
        aid, bid = alice.id, bob.id
        a_doc = Document(owner_id=aid, original_filename="router-a.pdf", storage_ref="local:a", sha256="a" * 64, status="processed")
        a_pending = Document(owner_id=aid, original_filename="pending.pdf", storage_ref="local:pending", sha256="b" * 64, status="uploaded")
        b_doc = Document(owner_id=bid, original_filename="confidential-b.pdf", storage_ref="local:b", sha256="c" * 64, status="processed")
        db.add_all([a_doc, a_pending, b_doc]);db.flush()
        def session(owner, doc, status, when, total, correct):
            return QuizSession(owner_id=owner, document_id=doc.id, status=status, total_questions=total,
                correct_count=correct, submitted_at=when, selection_json={"status": "ready", "fallback_reasons": []})
        db.add_all([
            session(aid, a_doc, "submitted", now-timedelta(days=1), 2, 1),
            session(aid, a_doc, "submitted", now, 5, 4),
            session(aid, a_doc, "in_progress", None, 12, None),
            session(bid, b_doc, "submitted", now, 10, 10),
        ])
        db.add_all([
            LearnerMastery(learner_id=aid, concept_id="routing", mastery=0.2, parameter_version="assumed-v1", updated_at=now),
            LearnerMastery(learner_id=aid, concept_id="switching", mastery=0.6, parameter_version="assumed-v1", updated_at=now),
            LearnerMastery(learner_id=aid, concept_id="dns", mastery=0.9, parameter_version="assumed-v1", updated_at=now),
            LearnerMastery(learner_id=bid, concept_id="bob-private", mastery=0.01, parameter_version="assumed-v1", updated_at=now),
        ])
        db.commit()
    def override_db():
        with Session(engine) as s: yield s
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            yield client, engine, {"Authorization": "Bearer " + create_access_token(aid, settings)}, {"Authorization": "Bearer " + create_access_token(bid, settings)}
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_dashboard_requires_auth(dashboard_ctx):
    client, _, _, _ = dashboard_ctx
    assert client.get("/api/v1/dashboard/me/overview").status_code == 401


def test_dashboard_aggregations_are_scoped_and_weighted(dashboard_ctx):
    client, _, alice, _ = dashboard_ctx
    response = client.get("/api/v1/dashboard/me/overview", headers=alice)
    assert response.status_code == 200, response.text
    payload = response.json()
    summary = payload["summary"]
    assert summary["total_documents"] == 2
    assert summary["processed_documents"] == 1
    assert summary["completed_quizzes"] == 2
    assert summary["total_questions_answered"] == 7
    assert summary["correct_answers"] == 5
    assert summary["accuracy_percent"] == 71.43  # per-question accuracy
    assert summary["average_quiz_score_percent"] == 65.0  # per-quiz average
    assert summary["latest_quiz_score_percent"] == 80.0
    assert len(payload["score_trend"]) == 2
    assert [p["score_percent"] for p in payload["score_trend"]] == [50.0, 80.0]
    assert [p["score_percent"] for p in payload["recent_quizzes"]] == [80.0, 50.0]
    assert payload["mastery_distribution"]["total"] == 3
    assert payload["mastery_distribution"]["weak"] + payload["mastery_distribution"]["medium"] + payload["mastery_distribution"]["strong"] == 3
    assert payload["focus_concepts"][0]["concept_id"] == "routing"
    assert payload["bkt_parameter_versions"] == ["assumed-v1"]
    assert "confidential-b.pdf" not in response.text
    assert "bob-private" not in response.text
    assert "correct_option_id" not in response.text


def test_dashboard_other_user_not_included(dashboard_ctx):
    client, _, _, bob = dashboard_ctx
    response = client.get("/api/v1/dashboard/me/overview", headers=bob)
    assert response.status_code == 200
    assert response.json()["summary"]["total_documents"] == 1
    assert response.json()["summary"]["completed_quizzes"] == 1
    assert response.json()["summary"]["accuracy_percent"] == 100
    assert "router-a.pdf" not in response.text
    assert "routing" not in response.text


def test_dashboard_recent_limit_validation(dashboard_ctx):
    client, _, alice, _ = dashboard_ctx
    assert client.get("/api/v1/dashboard/me/overview?recent_limit=0", headers=alice).status_code == 422
    assert client.get("/api/v1/dashboard/me/overview?recent_limit=31", headers=alice).status_code == 422
    data = client.get("/api/v1/dashboard/me/overview?recent_limit=1", headers=alice).json()
    assert len(data["recent_quizzes"]) == 1
    assert len(data["score_trend"]) == 1
    # Even when chart is truncated, summary includes all completed quizzes.
    assert data["summary"]["completed_quizzes"] == 2


def test_dashboard_is_read_only(dashboard_ctx):
    client, engine, alice, _ = dashboard_ctx
    with Session(engine) as db:
        before = db.query(QuizSession).count(), db.query(LearnerMastery).count()
    assert client.get("/api/v1/dashboard/me/overview", headers=alice).status_code == 200
    with Session(engine) as db:
        after = db.query(QuizSession).count(), db.query(LearnerMastery).count()
    assert after == before


def test_dashboard_empty_profile():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    settings = Settings(_env_file=None, environment="test", jwt_secret_key="empty-dashboard-secret-123456789012345", database_url="sqlite+pysqlite:///:memory:")
    with Session(engine) as db:
        user = User(email="empty@example.org", full_name="New", password_hash=hash_password("StrongPass2026!"))
        db.add(user); db.commit(); user_id = user.id
    def override_db():
        with Session(engine) as session: yield session
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/dashboard/me/overview", headers={"Authorization": "Bearer " + create_access_token(user_id, settings)})
            assert response.status_code == 200, response.text
            data = response.json()
            assert data["summary"]["accuracy_percent"] is None
            assert data["summary"]["average_quiz_score_percent"] is None
            assert data["summary"]["latest_quiz_score_percent"] is None
            assert data["mastery_distribution"]["total"] == 0
            assert data["score_trend"] == []
    finally:
        app.dependency_overrides.clear(); engine.dispose()
