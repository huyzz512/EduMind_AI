"""Step 7: fixture embeddings in isolated SQLite; never writes local PostgreSQL."""
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Document, SourceChunk, User
from app.db.session import get_db
from app.main import app
from app.services.embedding_provider import get_embedding_service
from app.services.retrieval_pg import metadata_key, chunk_from_db, PGVectorStore


@pytest.fixture
def env():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def foreign_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(
        _env_file=None, environment="test", embedding_mode="fixture_test",
        jwt_secret_key="fixture-jwt-secret-key-is-long-enough-1234567890",
        database_url="sqlite+pysqlite:///:memory:",
    )
    with Session(engine) as s:
        a = User(full_name="Alice", email="alice@demo.test", password_hash=hash_password("pass12345678"))
        b = User(full_name="Bob", email="bob@demo.test", password_hash=hash_password("pass12345678"))
        s.add_all([a,b]); s.flush()
        doc_a = Document(owner_id=a.id, status="processed", original_filename="router.pdf", storage_ref="test:router", sha256="a"*64)
        doc_b = Document(owner_id=b.id, status="processed", original_filename="switch.pdf", storage_ref="test:switch", sha256="b"*64)
        s.add_all([doc_a, doc_b]); s.flush()
        for doc, text, chunk_id in [(doc_a, "Router chuyen tiep goi tin IP.", "source-router"), (doc_b, "Switch chuyen tiep frame Ethernet.", "source-switch")]:
            span = {"block_id":"block-1", "page_number":1, "raw_start":0, "raw_end":len(text), "chunk_start":0, "chunk_end":len(text), "mapping_status":"exact"}
            s.add(SourceChunk(id=chunk_id, document_id=doc.id, text=text, page_from=1, page_to=1, chunk_index=0,
                              source_block_ids=["block-1"], source_spans=[span], token_count=len(text.split()),
                              content_sha256=sha256(text.encode()).hexdigest(), dataset_version="test",
                              pipeline_version="0.1.0", parser_version="test", chunker_version="test", tokenizer_version="whitespace-v1"))
        a_id, b_id, doc_a_id, doc_b_id = a.id, b.id, doc_a.id, doc_b.id
        s.commit()

    def override_db():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    tokens = {
        "alice": {"Authorization": "Bearer " + create_access_token(a_id,settings)},
        "bob": {"Authorization": "Bearer " + create_access_token(b_id,settings)},
    }
    try:
        with TestClient(app) as client:
            yield client, engine, settings, tokens, doc_a_id, doc_b_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_index_and_search_returns_source_evidence(env):
    client, _, _, headers, alice_doc, _ = env
    route = f"/api/v1/retrieval/documents/{alice_doc}/index"
    response = client.post(route, headers=headers["alice"])
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "indexed"
    assert response.json()["chunks_indexed"] == 1
    assert response.json()["embedding_mode"] == "fixture_test"
    assert client.post(route, headers=headers["alice"]).json()["status"] == "already_indexed"
    search = client.post("/api/v1/retrieval/search", headers=headers["alice"],
                         json={"query":"Router IP", "document_ids":[alice_doc], "top_k":5, "token_budget":512})
    assert search.status_code == 200, search.text
    payload = search.json()
    assert payload["generated_answer"] is None
    assert payload["embedding_mode"] == "fixture_test"
    assert payload["context"]["status"] == "ready"
    assert payload["context"]["passages"][0]["chunk"]["chunk_id"] == "source-router"
    ref = payload["context"]["evidence_references"][0]
    assert ref["quote"] == "Router chuyen tiep goi tin IP."
    assert ref["claim_status"] == "uncertain_claim"


def test_bob_cannot_index_or_search_alice_document(env):
    client, _, _, headers, alice_doc, bob_doc = env
    assert client.post(f"/api/v1/retrieval/documents/{alice_doc}/index", headers=headers["bob"]).status_code == 404
    for body in ({"query":"Router", "document_ids":[alice_doc]},
                 {"query":"Router", "document_ids":[alice_doc,bob_doc]}):
        resp = client.post("/api/v1/retrieval/search", headers=headers["bob"], json=body)
        assert resp.status_code == 404
    assert client.post("/api/v1/retrieval/search", json={"query":"Router", "document_ids":[alice_doc]}).status_code == 401


def test_disabled_embedding_has_clear_503(env):
    client, engine, settings, headers, alice_doc, _ = env
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"embedding_mode":"disabled"})
    result = client.post(f"/api/v1/retrieval/documents/{alice_doc}/index", headers=headers["alice"])
    assert result.status_code == 503


def test_fixture_forbidden_in_production_and_model_identity_changes(env):
    _, _, settings, _, _, _ = env
    with pytest.raises(Exception):
        get_embedding_service(settings.model_copy(update={"environment":"production"}))
    from edumind_ai_core.contracts.retrieval import EmbeddingMetadata
    first = get_embedding_service(settings).get_model_metadata()
    second = EmbeddingMetadata.model_validate({**first.model_dump(), "model_revision":"other-revision"})
    assert metadata_key(first) != metadata_key(second)


def test_invalid_request_rejected_before_vector_query(env):
    client, _, _, headers, alice_doc, _ = env
    for body in ({"query":"A", "document_ids":[alice_doc]},
                 {"query":"Router", "document_ids":[]},
                 {"query":"Router", "document_ids":[alice_doc], "top_k":100}):
        assert client.post("/api/v1/retrieval/search", headers=headers["alice"], json=body).status_code == 422


def test_db_model_chunk_lineage_roundtrip(env):
    _, engine, _, _, alice_doc, _ = env
    with Session(engine) as db:
        row = db.get(SourceChunk, "source-router")
        core_chunk = chunk_from_db(row)
        assert core_chunk.chunk_id == "source-router"
        assert core_chunk.source_spans[0].raw_end == len(core_chunk.text)
