"""Step 8 real API with fixture AI, SQLite in RAM. Never touches PostgreSQL."""
from hashlib import sha256
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import User, Document, SourceChunk, LearningArtifact, ChunkEmbedding
from app.db.session import get_db
from app.main import app


@pytest.fixture
def sample():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def fk(dbapi_conn, _record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings = Settings(_env_file=None, environment="test", embedding_mode="fixture_test", llm_mode="fixture_test",
        jwt_secret_key="test-only-secret-123456789012345678901234", database_url="sqlite+pysqlite:///:memory:")
    with Session(engine) as db:
        u1 = User(email="alice@unit.test", full_name="Alice", password_hash=hash_password("securepass123"))
        u2 = User(email="bob@unit.test", full_name="Bob", password_hash=hash_password("securepass123"))
        db.add_all([u1, u2]); db.flush()
        a = Document(owner_id=u1.id, status="processed", original_filename="internet.pdf", storage_ref="fixture:internet", sha256="a"*64)
        b = Document(owner_id=u2.id, status="processed", original_filename="secret.pdf", storage_ref="fixture:secret", sha256="b"*64)
        db.add_all([a, b]); db.flush()
        examples = [(a, 'router', 'Router là thiết bị định tuyến gói IP.'), (a, 'switch', 'Switch là thiết bị chuyển mạch mạng.'), (a, 'dns', 'DNS là hệ thống phân giải tên miền.'), (b, 'hidden', 'Private document là bí mật.')]
        for doc, chunk_id, paragraph in examples:
            span = {"block_id": f"block-{chunk_id}", "page_number": 1, "raw_start": 0, "raw_end": len(paragraph), "chunk_start": 0, "chunk_end": len(paragraph), "mapping_status":"exact"}
            db.add(SourceChunk(id=chunk_id, document_id=doc.id, text=paragraph, page_from=1, page_to=1, chunk_index=len(db.new),
                source_block_ids=[f"block-{chunk_id}"], source_spans=[span], token_count=len(paragraph.split()),
                content_sha256=sha256(paragraph.encode()).hexdigest(), dataset_version="test-v1", pipeline_version="0.1.0",
                parser_version="test",chunker_version="test", tokenizer_version="whitespace-v1"))
        aid,bid,doc_a,doc_b=u1.id,u2.id,a.id,b.id
        db.commit()
    def override_db():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            alice={"Authorization":"Bearer "+create_access_token(aid, settings)}
            bob={"Authorization":"Bearer "+create_access_token(bid, settings)}
            yield client, engine, settings, alice, bob, doc_a, doc_b
    finally:
        app.dependency_overrides.clear(); engine.dispose()


def body(kind="summary"):
    return {"artifact_type":kind,"query":"khái niệm thiết bị mạng","topic":"Mạng máy tính", "top_k":5,"token_budget":1024}


def index(client, doc, headers):
    resp=client.post(f"/api/v1/retrieval/documents/{doc}/index", headers=headers)
    assert resp.status_code == 200, resp.text


def test_generate_summary_saves_gate_and_does_not_invent(sample):
    client, engine, _, alice, _, doc, _=sample
    index(client, doc, alice)
    result=client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body())
    assert result.status_code==200, result.text
    p=result.json()
    assert p['mode']=='fixture_test'
    assert p['status'] in ('accepted','needs_review','rejected')
    assert (p['payload'] is not None) == (p['status']=='accepted')
    with Session(engine) as db:
        rows=db.query(LearningArtifact).all()
        assert len(rows)==1
        assert rows[0].quality_json['validation_status']==p['status']
        assert rows[0].candidate_json['artifact_type']=='summary'
    second=client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body())
    assert second.status_code==200 and second.json()['id']==p['id']
    assert len(client.get(f'/api/v1/learning/documents/{doc}/artifacts', headers=alice).json())==1


def test_flashcard_and_mindmap(sample):
    client, _, _, alice, _, doc, _=sample
    index(client, doc, alice)
    for kind in ('flashcard','mindmap'):
        resp=client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body(kind))
        assert resp.status_code==200, resp.text
        if resp.json()['status']=='accepted':
            p=resp.json()['payload']; assert p['kind']==kind
            if kind=='mindmap': assert isinstance(p['nodes'],list)
            if kind=='flashcard': assert p['front'] and p['back']


def test_auth_scope_and_missing_document(sample):
    c, engine, _, alice, bob, doc_a, doc_b=sample
    assert c.post(f'/api/v1/learning/documents/{doc_a}/generate', json=body()).status_code==401
    assert c.post(f'/api/v1/learning/documents/{doc_a}/generate', headers=bob, json=body()).status_code==404
    assert c.get(f'/api/v1/learning/documents/{doc_a}/artifacts', headers=bob).status_code==404
    assert c.get(f'/api/v1/learning/documents/{doc_b}/artifacts', headers=alice).status_code==404
    # Generation now indexes the authorized document on demand. Verify both
    # that behavior and isolation instead of expecting the old manual-index 409.
    with Session(engine) as db:
        assert db.query(ChunkEmbedding).count() == 0
    response = c.post(f'/api/v1/learning/documents/{doc_a}/generate', headers=alice, json=body())
    assert response.status_code == 200, response.text
    with Session(engine) as db:
        assert {row.document_id for row in db.query(SourceChunk).join(
            ChunkEmbedding, SourceChunk.id == ChunkEmbedding.chunk_id).all()} == {doc_a}
        assert db.query(ChunkEmbedding).count() == 3


def test_generation_without_source_chunks_still_refuses_to_invent(sample):
    c, engine, _, alice, _, doc_a, _ = sample
    with Session(engine) as db:
        original = db.get(Document, doc_a)
        empty = Document(owner_id=original.owner_id, status="processed", original_filename="empty.pdf",
                         storage_ref="fixture:empty", sha256="c" * 64)
        db.add(empty)
        db.commit()
        empty_id = empty.id
    response = c.post(f'/api/v1/learning/documents/{empty_id}/generate', headers=alice, json=body())
    assert response.status_code == 409
    with Session(engine) as db:
        assert db.query(LearningArtifact).filter_by(document_id=empty_id).count() == 0


def test_source_navigation_is_owner_scoped_accepted_only_and_revalidates_quote(sample):
    c, engine, _, alice, bob, document_id, other_document_id = sample
    with Session(engine) as db:
        document = db.get(Document, document_id)
        chunk = db.get(SourceChunk, "router")
        ref = {"evidence_id": "e-source", "document_id": document_id, "source_chunk_id": chunk.id,
               "quote": chunk.text, "page_from": 1, "page_to": 1, "chunk_start": 0, "chunk_end": len(chunk.text)}
        accepted = LearningArtifact(id="source-accepted", document_id=document_id, candidate_id="source-candidate",
            artifact_type="flashcard", mode="fixture_test", validation_status="accepted", topic="router", query="router",
            candidate_json={"payload": {"correct_option_id": "NEVER-EXPOSE"}},
            quality_json={"source_revision_sha256": document.sha256, "evidence_ids": ["e-source", "forged"],
                          "source_references": [ref, {**ref, "evidence_id": "forged", "quote": "invented quote"},
                                                {**ref, "document_id": other_document_id}]})
        pending = LearningArtifact(id="source-review", document_id=document_id, candidate_id="review-source",
            artifact_type="summary", mode="fixture_test", validation_status="needs_review", topic="router", query="router",
            candidate_json={}, quality_json={})
        db.add_all([accepted, pending]); db.commit()
    path = f"/api/v1/learning/documents/{document_id}/artifacts/source-accepted/sources"
    assert c.get(path).status_code == 401
    assert c.get(path, headers=bob).status_code == 404
    response = c.get(path, headers=alice)
    assert response.status_code == 200
    assert len(response.json()["references"]) == 1
    assert response.json()["references"][0]["source_chunk_id"] == "router"
    assert "NEVER-EXPOSE" not in response.text
    assert c.get(path.replace("source-accepted", "source-review"), headers=alice).status_code == 404
    with Session(engine) as db:
        db.get(Document, document_id).sha256 = "d" * 64
        db.commit()
    assert c.get(path, headers=alice).json() == {"references": [], "status": "source_metadata_unavailable"}


def test_generated_source_snapshots_are_metadata_in_backend_not_ai_contract(sample):
    c, engine, _, alice, _, doc_id, _ = sample
    response = c.post(f"/api/v1/learning/documents/{doc_id}/generate", headers=alice, json=body())
    assert response.status_code == 200
    with Session(engine) as db:
        row = db.get(LearningArtifact, response.json()["id"])
        assert row.quality_json["source_revision_sha256"] == "a" * 64
        assert row.quality_json["source_references"]
        assert "source_references" not in row.candidate_json


def test_invalid_input_and_missing_modes(sample):
    c, _, settings, alice, _, doc, _=sample
    assert c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json={**body(), 'artifact_type':'quiz'}).status_code==422
    assert c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json={**body(), 'token_budget':0}).status_code==422
    index(c,doc,alice)
    app.dependency_overrides[get_settings]=lambda: settings.model_copy(update={'llm_mode':'disabled'})
    assert c.post(f'/api/v1/learning/documents/{doc}/generate', headers=alice,json=body()).status_code==503
    app.dependency_overrides[get_settings]=lambda: settings.model_copy(update={'environment':'production'})
    assert c.post(f'/api/v1/learning/documents/{doc}/generate', headers=alice,json=body()).status_code==503


def test_review_content_hidden_even_if_stored(sample):
    c,engine,_,alice,_,doc,_=sample
    with Session(engine) as db:
        db.add(LearningArtifact(id='review-draft', document_id=doc,candidate_id='test-artifact',artifact_type='summary',mode='fixture_test',
            validation_status='needs_review',topic='test',query='test',candidate_json={'payload': {'kind':'summary','summary_text':'unverified'}},
            quality_json={'dqs':None,'warnings':['needs_review'], 'rejection_reasons':[], 'evidence_ids':[]}))
        db.commit()
    result=c.get(f'/api/v1/learning/documents/{doc}/artifacts',headers=alice).json()
    assert len(result)==1
    assert result[0]['payload'] is None and result[0]['status']=='needs_review'
    assert result[0]['quality_components']['grounding'] is None


def test_external_llm_requires_explicit_consent_before_provider_call(sample):
    c, _, settings, alice, _, doc, _ = sample
    # LLM real_model; no key is configured. Consent gate must run before provider selection.
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"llm_mode": "real_model"})
    r = c.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body())
    assert r.status_code == 403 and "consent" in r.json()["detail"].lower()


def test_optional_semantic_review_is_wired_only_when_opted_in(sample, monkeypatch):
    client, _, settings, alice, _, doc, _ = sample
    index(client, doc, alice)
    from edumind_ai_core.providers.fixture import FixtureLLMProvider
    from app.services import learning
    from app.core.config import get_settings
    # Fixture provider makes this integration test free of real API calls.
    monkeypatch.setattr(learning, "get_llm_provider", lambda _settings: FixtureLLMProvider())
    calls = []
    def fake_review(*args, **kwargs):
        calls.append(kwargs)
        return None  # unavailable review must never bypass Quality Gate
    monkeypatch.setattr(learning, "build_quality_review", fake_review)
    new_settings = settings.model_copy(update={"llm_mode": "real_model", "quality_semantic_review_enabled": True})
    app.dependency_overrides[get_settings] = lambda: new_settings
    response = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice,
                           json={**body(), "allow_external_processing": True})
    assert response.status_code == 200, response.text
    assert len(calls) == 1
    assert calls[0]["evidence"]  # reviewer receives the already linked evidence


def test_semantic_review_does_not_run_without_explicit_consent(sample, monkeypatch):
    c, _, settings, alice, _, doc, _ = sample
    from app.core.config import get_settings
    from app.services import learning
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"llm_mode": "real_model", "quality_semantic_review_enabled": True}
    )
    monkeypatch.setattr(learning, "build_quality_review",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not call review")))
    assert c.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body()).status_code == 403


def test_provider_auth_failure_preserves_safe_code_without_signing_student_out(sample, monkeypatch):
    from edumind_ai_core.contracts.errors import fail
    from app.services import learning
    c, _, _, alice, _, doc, _ = sample
    index(c, doc, alice)

    class DeniedProvider:
        def generate(self, request):
            raise fail('provider_authentication', 'private upstream credential must never leak', 'provider')

    monkeypatch.setattr(learning, 'get_llm_provider', lambda _: DeniedProvider())
    response = c.post(f'/api/v1/learning/documents/{doc}/generate', headers=alice, json=body('mcq'))
    assert response.status_code == 503
    assert response.json()['detail'] == 'AI processing failed: provider_authentication'
    assert response.headers['x-request-id']
    assert 'private upstream credential' not in response.text
