"""All tests use an in-memory SQLite DB, never the configured PostgreSQL."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import JWT_AUDIENCE, JWT_ISSUER, hash_password
from app.db.base import Base
from app.db.models import Document, User
from app.db.session import get_db
from app.main import app

TEST_JWT_KEY = "tests-only-jwt-signing-key-not-a-real-secret-123456"


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_fk(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)  # Isolated test database ONLY.

    def override_db():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    # Create settings without reading real backend/.env.
    fake_settings = Settings(
        _env_file=None,
        jwt_secret_key=TEST_JWT_KEY,
        database_url="sqlite+pysqlite:///:memory:",
    )
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: fake_settings
    try:
        with TestClient(app) as c:
            yield c, engine
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_settings, None)
        engine.dispose()


def register(c, email="STUDENT@example.com", password="strong-password-123"):
    return c.post("/api/v1/auth/register", json={
        "email": email,
        "full_name": "Sinh vien Demo",
        "password": password,
    })


def login(c, email="student@example.com", password="strong-password-123"):
    return c.post("/api/v1/auth/login", data={
        "username": email,
        "password": password,
    })


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_creates_normalized_user_without_password_exposure(client):
    c, _ = client
    response = register(c)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["email"] == "student@example.com"
    assert data["role"] == "user"
    assert "password_hash" not in data
    assert "password" not in data


def test_duplicate_email_returns_409(client):
    c, _ = client
    assert register(c).status_code == 201
    assert register(c, email="student@example.com").status_code == 409


def test_rejects_short_password_and_invalid_email(client):
    c, _ = client
    assert register(c, email="bad@example.com", password="short").status_code == 422
    assert register(c, email="not-an-email").status_code == 422


def test_user_cannot_set_admin_role_through_registration(client):
    c, _ = client
    resp = c.post("/api/v1/auth/register", json={
        "email": "student@example.com", "full_name": "Demo", "password": "strong-password-123",
        "role": "admin",
    })
    assert resp.status_code == 422  # Public clients may not send role.
    assert register(c).json()["role"] == "user"


def test_login_me_and_invalid_password(client):
    c, _ = client
    register(c)
    wrong = login(c, password="wrong-password")
    assert wrong.status_code == 401
    assert "access_token" not in wrong.json()
    correct = login(c)
    assert correct.status_code == 200
    assert correct.json()["token_type"] == "bearer"
    token = correct.json()["access_token"]
    me = c.get("/api/v1/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["email"] == "student@example.com"
    assert me.json()["role"] == "user"


def test_protected_endpoint_requires_valid_token(client):
    c, _ = client
    assert c.get("/api/v1/auth/me").status_code == 401
    assert c.get("/api/v1/auth/me", headers=bearer("invalid.token.parts")).status_code == 401


def test_expired_access_token_rejected(client):
    c, engine = client
    register(c)
    with Session(engine) as s:
        user = s.query(User).filter_by(email="student@example.com").one()
        user_id = user.id
    now = datetime.now(timezone.utc)
    expired = jwt.encode({
        "sub": user_id,
        "iat": now - timedelta(minutes=5),
        "exp": now - timedelta(minutes=1),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "type": "access",
    }, TEST_JWT_KEY, algorithm="HS256")
    assert c.get("/api/v1/auth/me", headers=bearer(expired)).status_code == 401


def test_deactivated_user_cannot_use_old_token(client):
    c, engine = client
    register(c)
    token = login(c).json()["access_token"]
    with Session(engine) as s:
        user = s.query(User).filter_by(email="student@example.com").one()
        user.is_active = False
        s.commit()
    assert c.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401
    assert login(c).status_code == 401


def test_admin_route_rejects_user_and_allows_admin(client):
    c, engine = client
    register(c)
    token = login(c).json()["access_token"]
    assert c.get("/api/v1/admin/overview", headers=bearer(token)).status_code == 403
    with Session(engine) as s:
        user = s.query(User).filter_by(email="student@example.com").one()
        user.role = "admin"  # Server-side promotion only; never public signup.
        s.commit()
    overview = c.get("/api/v1/admin/overview", headers=bearer(token))
    assert overview.status_code == 200
    assert overview.json()["users"] == 1


def test_document_ownership_prevents_cross_user_access(client):
    c, engine = client
    register(c, email="alice@example.com")
    register(c, email="bob@example.com")
    with Session(engine) as s:
        alice = s.query(User).filter_by(email="alice@example.com").one()
        s.add(Document(
            owner_id=alice.id, original_filename="alice.pdf",
            storage_ref="test:alice.pdf", sha256="a"*64,
        ))
        s.commit()
        doc_id = s.query(Document).one().id
    bob_token = login(c, email="bob@example.com").json()["access_token"]
    alice_token = login(c, email="alice@example.com").json()["access_token"]
    assert c.get("/api/v1/documents", headers=bearer(bob_token)).json() == []
    assert c.get(f"/api/v1/documents/{doc_id}", headers=bearer(bob_token)).status_code == 404
    doc = c.get(f"/api/v1/documents/{doc_id}", headers=bearer(alice_token))
    assert doc.status_code == 200
    assert doc.json()["original_filename"] == "alice.pdf"


def test_openapi_exposes_oauth2_authentication(client):
    c, _ = client
    schema = c.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]["type"] == "oauth2"
