"""Test persistent HttpOnly browser sessions using isolated SQLite only.

No connection to a real PostgreSQL DB and no OpenAI/BGE calls.
"""
import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(_env_file=None, environment="test",
        database_url="sqlite+pysqlite:///:memory:",
        jwt_secret_key="test-session-secret-that-is-long-enough-for-hs256-signing",
        auth_rate_limit_enabled=False, browser_session_hours=72)
    app = create_app(settings_override=settings)
    def _db():
        with Session(engine) as s: yield s
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _db

    @app.post("/api/v1/test/write", include_in_schema=False)
    def write(user: User = Depends(get_current_user)):
        return {"user_id": user.id}
    with TestClient(app) as c:
        yield c, settings
    engine.dispose()


def _register_and_login(c):
    created = c.post("/api/v1/auth/register", json={
        "email": "student@example.com", "full_name": "Sinh vien Demo", "password": "strongpassword123",
    })
    assert created.status_code == 201, created.text
    logged = c.post("/api/v1/auth/session-login", data={
        "username": "student@example.com", "password": "strongpassword123",
    }, headers={"Origin": "http://127.0.0.1:3000"})
    assert logged.status_code == 200, logged.text
    return created.json(), logged


def test_cookie_persists_after_page_reload_and_is_httponly(client):
    c, _ = client
    user, logged = _register_and_login(c)
    cookie = logged.headers.get("set-cookie", "").lower()
    assert "edumind_session=" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api/v1" in cookie
    assert "access_token" not in logged.text
    assert c.get("/api/v1/auth/me").json()["id"] == user["id"]
    # Reload simulation: JS state is discarded, cookie survives in browser.
    assert c.get("/api/v1/documents").status_code == 200
    assert c.get("/api/v1/documents").json() == []


def test_logout_clears_cookie_and_next_request_is_401(client):
    c, _ = client
    _register_and_login(c)
    resp = c.post("/api/v1/auth/session-logout", headers={"Origin": "http://127.0.0.1:3000"})
    assert resp.status_code == 204, resp.text
    assert c.get("/api/v1/auth/me").status_code == 401


def test_session_cookie_rejects_cross_site_post_but_bearer_still_works(client):
    c, settings = client
    user, _ = _register_and_login(c)
    assert c.post("/api/v1/test/write", headers={"Origin": "https://attacker.example"}).status_code == 403
    assert c.post("/api/v1/test/write").status_code == 403
    assert c.post("/api/v1/test/write", headers={"Origin": "http://127.0.0.1:3000"}).json() == {"user_id": user["id"]}
    token = create_access_token(user["id"], settings)
    assert c.post("/api/v1/test/write", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_wrong_password_has_no_session_and_separate_bearer_login_remains(client):
    c, _ = client
    created = c.post("/api/v1/auth/register", json={
        "email": "x@example.com", "full_name": "Sinh vien Demo", "password": "strongpassword123",
    })
    assert created.status_code == 201
    bad = c.post("/api/v1/auth/session-login", data={"username": "x@example.com", "password": "wrongpassword"})
    assert bad.status_code == 401 and "set-cookie" not in bad.headers
    regular = c.post("/api/v1/auth/login", data={"username": "x@example.com", "password": "strongpassword123"})
    assert regular.status_code == 200 and "access_token" in regular.json()
    assert c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {regular.json()['access_token']}"}).status_code == 200
