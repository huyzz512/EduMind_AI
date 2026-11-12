"""Offline v2 stage-3 preparation/ACL tests. Never call external OpenAI."""
from hashlib import sha256
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Document, User, DocumentAIState, AIJobV2
from app.db.session import get_db
from app.main import app
from app.services.v2_jobs import enqueue
from app.services.v2_preparation import PostgresPreparationRepository, PreparationFailure
from app.services.v2_retrieval_acl import authorized_scope, PGScopedLexicalSearcher
from app.workers.v2 import execute_one
from edumind_ai_core.v2.contracts import PreparationIdentity, PreparationOutput
from edumind_ai_core.contracts.retrieval import EmbeddingMetadata


@pytest.fixture
def v2_env(tmp_path):
    engine = create_engine('sqlite+pysqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    @event.listens_for(engine, 'connect')
    def fk(conn, _): conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    settings = Settings(_env_file=None, environment='test', upload_dir=tmp_path,
                        ai_v2_queue_enabled=True, ai_v2_preparation_enabled=True,
                        llm_mode='real_model', openai_api_key='test-only-not-real',
                        bge_model_revision='test-bge-revision', llm_model='openai-test',
                        jwt_secret_key='test-only-32-byte-secret-key-value')
    with factory() as db:
        a = User(email='stage3-a@v2.test', full_name='Alpha', password_hash=hash_password('password123'))
        b = User(email='stage3-b@v2.test', full_name='Bravo', password_hash=hash_password('password123'))
        db.add_all([a,b]);db.flush()
        data=b'%PDF-1.4\ntest stage3\n%%EOF'
        doc=Document(owner_id=a.id, original_filename='own.pdf', storage_ref='local:own', sha256=sha256(data).hexdigest(), status='processed')
        other=Document(owner_id=b.id, original_filename='other.pdf', storage_ref='local:other', sha256='b'*64,status='processed')
        db.add_all([doc,other]);db.flush()
        aid,bid,docid,otherid=a.id,b.id,doc.id,other.id
        db.commit()
    path=tmp_path/aid/f'{docid}.pdf';path.parent.mkdir(parents=True);path.write_bytes(data)
    def dependency():
        with factory() as db: yield db
    app.dependency_overrides[get_db]=dependency
    app.dependency_overrides[get_settings]=lambda:settings
    try:
        with TestClient(app) as c:
            hdr={'Authorization':'Bearer '+create_access_token(aid,settings),'Idempotency-Key':'stage3-preparation-123'}
            bad={'Authorization':'Bearer '+create_access_token(bid,settings),'Idempotency-Key':'stage3-preparation-456'}
            yield c,factory,settings,hdr,bad,docid,otherid
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_preparation_requires_consent_owner_and_feature_flag(v2_env):
    c,fac,settings,hdr,bad,doc,other=v2_env
    endpoint=f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    request={'job_type':'knowledge_prepare'}
    assert c.post(endpoint,headers=hdr,json=request).status_code==403
    assert c.post(endpoint,headers=bad,json={**request,'allow_external_processing':True}).status_code==404
    assert c.post(f'/api/v1/pipeline-v2/documents/{other}/jobs',headers=hdr,
                  json={**request,'allow_external_processing':True}).status_code==404
    response=c.post(endpoint,headers=hdr,json={**request,'allow_external_processing':True})
    assert response.status_code==202,response.text
    assert response.json()['result'] is None
    duplicate=c.post(endpoint,headers=hdr,json={**request,'allow_external_processing':True})
    assert duplicate.status_code==202 and duplicate.json()['created'] is False
    with fac() as db:
        jobs=db.scalars(select(AIJobV2)).all()
        assert len(jobs)==1 and jobs[0].request_json['allow_external_processing'] is True
    app.dependency_overrides[get_settings]=lambda:settings.model_copy(update={'ai_v2_preparation_enabled':False})
    assert c.post(endpoint,headers={**hdr,'Idempotency-Key':'stage3-another-123'},
                  json={**request,'allow_external_processing':True}).status_code==503


def test_preflight_rejects_external_processing_flag(v2_env):
    c,fac,settings,hdr,bad,doc,other=v2_env
    resp=c.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs',headers=hdr,
                json={'job_type':'document_preflight','allow_external_processing':True})
    assert resp.status_code==422


def test_preparation_repository_versioned_atomic_cache(v2_env):
    _c,factory,settings,_a,_b,doc,_other=v2_env
    with factory() as db:
        d=db.get(Document,doc)
        identity=PreparationIdentity(document_id=doc, document_hash=d.sha256,
            chunking_version='structure-v1', embedding_revision='test-revision',
            extraction_model='openai-test', extraction_prompt_version='test-prompt')
        repository=PostgresPreparationRepository(db,identity)
        output=PreparationOutput(identity=identity, status='insufficient_knowledge',
                                 units=(), evidence=(), provider_runs=())
        assert repository.load(identity.cache_key) is None
        repository.save(identity.cache_key,output)
        assert repository.load(identity.cache_key)==output
        repository.save(identity.cache_key,output)
        assert len(db.scalars(select(DocumentAIState)).all())==1
        with pytest.raises(ValueError): repository.load('wrong-cache')
    # A different owner cannot list this document's preparation state.
    with factory() as db:
        from app.api.v1.endpoints.pipeline_v2 import owned_document
        otheruser=db.scalar(select(User).where(User.email=='stage3-b@v2.test'))
        from fastapi import HTTPException
        with pytest.raises(HTTPException):owned_document(db,otheruser,doc)


def test_worker_preparation_never_returns_unreviewed_text(v2_env):
    c,factory,settings,hdr,_b,doc,_other=v2_env
    resp=c.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs',headers=hdr,
                json={'job_type':'knowledge_prepare','allow_external_processing':True})
    job_id=resp.json()['id']
    with patch('app.workers.v2.prepare_document',return_value={
        'status':'insufficient_knowledge','units_valid':0,'evidence_verified':0,'cached':False}) as prep:
        assert execute_one(factory,settings)
        assert prep.call_count==1
    payload=c.get(f'/api/v1/pipeline-v2/jobs/{job_id}',headers=hdr).json()
    assert payload['status']=='completed' and payload['result']['units_valid']==0
    assert 'payload_json' not in repr(payload)


def test_scoped_retrieval_acl_enforced_before_search(v2_env):
    c,factory,settings,hdr,bad,doc,other=v2_env
    with factory() as db:
        owner=db.scalar(select(User).where(User.email=='stage3-a@v2.test'))
        assert authorized_scope(db,owner.id,[doc]) == (doc,)
        with pytest.raises(PermissionError):authorized_scope(db,owner.id,[doc,other])
        with pytest.raises(ValueError):authorized_scope(db,owner.id,[])
        metadata=EmbeddingMetadata(model_id='bge-m3',model_revision='test',dimension=1024,
                                  normalized=True,metric='cosine',mode='real_model')
        lexical=PGScopedLexicalSearcher(db,owner_id=owner.id,metadata=metadata)
        sql=str(lexical._statement('machine learning',[doc],5).compile(
            dialect=postgresql.dialect(),compile_kwargs={'literal_binds':True}))
        assert 'documents.owner_id' in sql and 'documents.id IN' in sql
        assert 'to_tsvector' in sql and 'plainto_tsquery' in sql
        with pytest.raises(RuntimeError):lexical.search('machine learning',authorized_document_ids=[doc],limit=5)


def test_preparation_preview_persists_and_reuses_cache_without_provider(v2_env):
    _c, factory, settings, _h, _b, doc, _other = v2_env
    from app.db.models import SourceChunk
    from app.services.v2_preparation import prepare_document
    from edumind_ai_core.v2.contracts import PreparationOutput
    with factory() as db:
        document = db.get(Document, doc)
        db.add(SourceChunk(id='stage3-chunk-1',document_id=doc,
            text='Học máy là một lĩnh vực trí tuệ nhân tạo.',
            page_from=1,page_to=1,chunk_index=0,
            source_block_ids=['stage3-block-1'],source_spans=[],
            chunker_version='structure-v1',pipeline_version='0.1.0',
            parser_version='pymupdf-v1',tokenizer_version='whitespace-v1'))
        db.commit()
        def offline_extract(self, request):
            return self.repository.save(request.identity.cache_key,
                PreparationOutput(identity=request.identity,units=(),evidence=(),
                                  provider_runs=(),status='insufficient_knowledge'))
        with patch('app.services.v2_preparation.KnowledgePreparer.prepare',offline_extract):
            result=prepare_document(db,document,settings,expected_sha256=document.sha256)
        assert result['status']=='insufficient_knowledge'
        assert result['cached'] is False
        with patch('app.services.v2_preparation.KnowledgePreparer.prepare',side_effect=AssertionError('cache not used')):
            reused=prepare_document(db,document,settings,expected_sha256=document.sha256)
        assert reused['cached'] is True
        assert result['preparation_key']==reused['preparation_key']


def test_cancelled_or_stale_lease_cannot_persist_preparation(v2_env):
    c, factory, settings, hdr, _b, doc, _other=v2_env
    from app.services.v2_jobs import claim_next
    from app.services.v2_preparation import PostgresPreparationRepository
    created=c.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs',headers=hdr,
                   json={'job_type':'knowledge_prepare','allow_external_processing':True})
    job_id=created.json()['id']
    with factory() as db:
        claim=claim_next(db,lease_seconds=60)
        assert claim and claim[0]==job_id
        document=db.get(Document,doc)
        ident=PreparationIdentity(document_id=doc,document_hash=document.sha256,
            chunking_version='structure-v1', embedding_revision='bge',
            extraction_model='test',extraction_prompt_version='test')
        repo=PostgresPreparationRepository(db,ident,job_id=job_id,lease_token=claim[1])
        repo.ensure_live_job()
    response=c.post(f'/api/v1/pipeline-v2/jobs/{job_id}/cancel',headers=hdr)
    assert response.status_code==200 and response.json()['cancel_requested']
    with factory() as db:
        repo=PostgresPreparationRepository(db,ident,job_id=job_id,lease_token=claim[1])
        with pytest.raises(PreparationFailure):repo.save(ident.cache_key,
            PreparationOutput(identity=ident,units=(),evidence=(),provider_runs=(),status='insufficient_knowledge'))
        assert len(db.scalars(select(DocumentAIState)).all())==0


def test_preparation_busy_defers_without_spending_provider_attempt(v2_env):
    from app.services.v2_preparation_lock import PreparationBusy
    c, factory, settings, hdr, _bad, doc, _other = v2_env
    response = c.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs', headers=hdr,
        json={'job_type': 'knowledge_prepare', 'allow_external_processing': True})
    with patch('app.workers.v2.prepare_document', side_effect=PreparationBusy()):
        assert execute_one(factory, settings)
    with factory() as db:
        job = db.get(AIJobV2, response.json()['id'])
        assert job.status == 'queued'
        assert job.current_stage == 'waiting_for_preparation'
        assert job.attempts == 0
        assert job.lease_token is None


def test_job_limit_does_not_reject_an_idempotent_replay(v2_env):
    c, factory, settings, hdr, _bad, doc, _other = v2_env
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={'ai_v2_max_active_jobs': 1})
    url = f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    body = {'job_type': 'document_preflight'}
    first = c.post(url, headers=hdr, json=body)
    assert first.status_code == 202
    replay = c.post(url, headers=hdr, json=body)
    assert replay.status_code == 202 and not replay.json()['created']
    limited = c.post(url, headers={**hdr, 'Idempotency-Key': 'another-key-12345'}, json=body)
    assert limited.status_code == 429
    assert limited.headers['retry-after'] == '60'
    with factory() as db:
        assert len(db.scalars(select(AIJobV2)).all()) == 1


def test_daily_paid_limit_also_counts_completed_jobs(v2_env):
    c, factory, settings, hdr, _bad, doc, _other = v2_env
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={'ai_v2_daily_paid_job_limit': 1})
    url = f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    body = {'job_type': 'knowledge_prepare', 'allow_external_processing': True}
    first = c.post(url, headers=hdr, json=body)
    assert first.status_code == 202
    with factory() as db:
        db.get(AIJobV2, first.json()['id']).status = 'completed'
        db.commit()
    assert c.post(url, headers=hdr, json=body).status_code == 202
    assert c.post(url, headers={**hdr, 'Idempotency-Key': 'paid-limit-another-123'}, json=body).status_code == 429
    assert c.post(url, headers={**hdr, 'Idempotency-Key': 'free-preflight-12345'},
                  json={'job_type': 'document_preflight'}).status_code == 202


@pytest.mark.parametrize('acquired', [True, False])
def test_preparation_lock_is_released_on_failure_and_not_returned_to_pool_locked(acquired):
    from unittest.mock import MagicMock
    from app.services.v2_preparation_lock import PreparationBusy, preparation_lock
    db = MagicMock()
    engine = db.get_bind.return_value
    engine.dialect.name = 'postgresql'
    connection = engine.connect.return_value.__enter__.return_value
    connection.scalar.return_value = acquired
    expected = RuntimeError if acquired else PreparationBusy
    with pytest.raises(expected):
        with preparation_lock(db, 'a' * 64):
            raise RuntimeError('provider failed')
    if acquired:
        assert 'pg_advisory_unlock' in str(connection.execute.call_args.args[0])
        connection.invalidate.assert_not_called()
    else:
        connection.execute.assert_not_called()


def test_preparation_lock_invalidates_connection_when_unlock_fails():
    from unittest.mock import MagicMock
    from app.services.v2_preparation_lock import preparation_lock
    db = MagicMock()
    db.get_bind.return_value.dialect.name = 'postgresql'
    connection = db.get_bind.return_value.connect.return_value.__enter__.return_value
    connection.scalar.return_value = True
    connection.execute.side_effect = RuntimeError('connection lost')
    with pytest.raises(RuntimeError):
        with preparation_lock(db, 'a' * 64):
            pass
    connection.invalidate.assert_called_once()
