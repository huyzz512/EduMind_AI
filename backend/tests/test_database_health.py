"""API test không cần PostgreSQL: override Engine bằng SQLite in-memory."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.db.session import get_engine
from app.main import app


def test_database_health_with_test_engine():
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    app.dependency_overrides[get_engine] = lambda: engine
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/health/db")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok", "database": "connected"}
    finally:
        app.dependency_overrides.pop(get_engine, None)
        engine.dispose()
