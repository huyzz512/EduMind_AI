"""Step 11 regression/security tests: TEMPORARY SQLite and isolated FastAPI app ONLY.

No real PostgreSQL, uploads, Gemini, BGE-M3 or user secrets are accessed.
"""
import json
import logging
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.observability import SafeJsonFormatter
from app.core.rate_limit import LocalAuthRateLimiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def hardened_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite+pysqlite:///:memory:",
        jwt_secret_key="unit-tests-only-long-random-placeholder-not-real-secret",
        auth_rate_limit_requests=2,
        auth_rate_limit_window_seconds=60,
    )
    instance = create_app(settings_override=settings)

    def override_db():
        with Session(engine) as session:
            yield session

    instance.dependency_overrides[get_db] = override_db
    instance.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(instance, raise_server_exceptions=False) as client:
            yield client, instance
    finally:
        instance.dependency_overrides.clear()
        engine.dispose()


def test_request_ids_generated_and_never_trust_client_supplied_value(hardened_client):
    client, _ = hardened_client
    first = client.get("/api/v1/health", headers={"X-Request-ID": "forged-credential-here"})
    second = client.get("/api/v1/health")
    assert first.status_code == second.status_code == 200
    assert first.headers["X-Request-ID"] != "forged-credential-here"
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]
    UUID(first.headers["X-Request-ID"])
    UUID(second.headers["X-Request-ID"])


def test_security_headers_and_private_no_store(hardened_client):
    client, _ = hardened_client
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "X-Request-ID" in r.headers


def test_validation_does_not_echo_password_or_original_input(hardened_client):
    client, _ = hardened_client
    secret = "SensitivePassword-NEVER-LOG-THIS"
    response = client.post("/api/v1/auth/register", json={
        "email": "invalid-address",
        "full_name": "Demo Student",
        "password": secret,
        "role": "admin",
    })
    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid request data"
    assert all("type" in err and "loc" in err for err in response.json()["errors"])
    assert secret not in response.text
    assert "input" not in response.text


def test_rate_limit_returns_429_and_retry_after(hardened_client):
    client, _ = hardened_client
    payload = {"email": "bad", "password": "short", "full_name": "A"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 422
    assert client.post("/api/v1/auth/register", json=payload).status_code == 422
    limited = client.post("/api/v1/auth/register", json=payload)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0
    assert limited.headers["Cache-Control"] == "no-store"


def test_rate_limit_both_auth_routes_and_ignores_spoofed_proxy(hardened_client):
    client, _ = hardened_client
    p = {"email": "bad", "password": "short", "full_name": "A"}
    client.post("/api/v1/auth/register", json=p, headers={"X-Forwarded-For": "1.1.1.1"})
    client.post("/api/v1/auth/register", json=p, headers={"X-Forwarded-For": "2.2.2.2"})
    limited = client.post("/api/v1/auth/login", data={"username": "x", "password": "y"},
                          headers={"X-Forwarded-For": "3.3.3.3"})
    assert limited.status_code == 429


def test_rate_limiter_sliding_window_and_capacity():
    limiter = LocalAuthRateLimiter(limit=2, window_seconds=10, max_clients=1)
    assert limiter.allow("peer1", now=0) == (True, 0)
    assert limiter.allow("peer1", now=1) == (True, 0)
    assert limiter.allow("peer1", now=2) == (False, 8)
    assert limiter.allow("peer2", now=2) == (False, 10)
    assert limiter.allow("peer1", now=10) == (True, 0)
    assert limiter.allow("peer2", now=11) == (False, 10)
    assert limiter.allow("peer2", now=21) == (True, 0)


def test_errors_dont_expose_exception_details(hardened_client):
    client, app = hardened_client
    secret = "database://password:must-never-leak"

    @app.get("/test-error", include_in_schema=False)
    def broken():
        raise RuntimeError(secret)

    response = client.get("/test-error?token=this-cannot-leak")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert secret not in response.text
    assert "this-cannot-leak" not in response.text
    assert "X-Request-ID" in response.headers


def test_logging_formatter_outputs_allowlist_only():
    record = logging.LogRecord(
        name="edumind.access", level=logging.INFO, pathname="", lineno=0,
        msg="request_finished", args=(), exc_info=None,
    )
    record.safe_fields = {
        "request_id": "test-id", "method": "POST", "route": "/api/v1/auth/login",
        "status_code": 401, "duration_ms": 4.2,
        "password": "secret-123", "authorization": "Bearer jwt.secret.payload",
        "query_string": "?api_key=secret", "email": "private@example.com",
    }
    text = SafeJsonFormatter().format(record)
    output = json.loads(text)
    assert output["route"] == "/api/v1/auth/login"
    assert output["request_id"] == "test-id"
    assert output["status_code"] == 401
    for forbidden in ("secret-123", "jwt.secret.payload", "private@example.com", "?api_key=secret"):
        assert forbidden not in text


def test_private_dashboard_requires_authorization(hardened_client):
    client, _ = hardened_client
    response = client.get("/api/v1/dashboard/me/overview")
    assert response.status_code == 401
    assert "Cache-Control" in response.headers


def test_unapproved_cors_origin_not_granted(hardened_client):
    client, _ = hardened_client
    r = client.options("/api/v1/auth/me", headers={
        "Origin": "https://unapproved.example",
        "Access-Control-Request-Method": "GET",
    })
    assert r.headers.get("access-control-allow-origin") is None


def test_production_disables_swagger_and_redoc():
    settings = Settings(_env_file=None, environment="production",
                        auth_rate_limit_enabled=False)
    app = create_app(settings_override=settings)
    with TestClient(app) as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/redoc").status_code == 404
        assert c.get("/openapi.json").status_code == 200  # Existing API contract unchanged.


def test_cors_allows_frontend_to_read_request_id(hardened_client):
    client, _ = hardened_client
    r = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    exposed = r.headers["access-control-expose-headers"].lower()
    assert "x-request-id" in exposed
    assert "retry-after" in exposed
