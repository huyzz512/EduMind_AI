"""Real concurrency/migration tests in a disposable local PostgreSQL cluster.

Opt in with EDUMIND_TEST_POSTGRES_BIN pointing at PostgreSQL's bin directory.
Never connects to DATABASE_URL or an existing PostgreSQL service. No AI calls.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import os
from pathlib import Path
import socket
import subprocess
import threading
from unittest.mock import patch

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import BackgroundTasks, UploadFile
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints.documents import upload_pdf
from app.core.config import Settings
from app.db.base import Base
from app.db.models import (AIJobV2, Document, DocumentAIState, EvidenceReferenceV2,
    KnowledgeUnitV2, ProcessingJob, SourceChunk, User, AIProviderCall, AIGenerationRunV2, AIQuizSubmissionV2)
from app.db.models.quiz import LearnerMastery
from app.services.pdf_jobs import claim_pdf
from app.services.v2_jobs import JobLimitExceeded, claim_next, enqueue, now
from app.services.v2_preparation import prepare_document
from app.services.v2_preparation_lock import PreparationBusy
from edumind_ai_core.v2.contracts import PreparationOutput

pytestmark = pytest.mark.skipif(not os.environ.get('EDUMIND_TEST_POSTGRES_BIN'),
    reason='Opt-in disposable PostgreSQL concurrency tests')


@pytest.fixture(scope='module')
def postgres_engine(tmp_path_factory):
    binary = Path(os.environ['EDUMIND_TEST_POSTGRES_BIN'])
    extension = '.exe' if os.name == 'nt' else ''
    cluster = tmp_path_factory.mktemp('edumind-postgres')
    data = cluster / 'data'
    # The socket only selects an unused port; pg_ctl fails safely if it is taken.
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    # pg_ctl's server children can inherit stdout handles on Windows. Pipes here
    # would make communicate() wait for the lifetime of the server, even after
    # pg_ctl exits. Write control output to a file instead.
    kwargs = {'stdin': subprocess.DEVNULL, 'timeout': 60}
    if os.name == 'nt':
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    def run(command):
        with (cluster / 'control.log').open('ab') as output:
            subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, check=True, **kwargs)

    run([str(binary / f'initdb{extension}'), '-D', str(data),
        '-U', 'edumind_test', '-A', 'trust', '--encoding=UTF8', '--no-locale'])
    control = [str(binary / f'pg_ctl{extension}'), '-D', str(data)]
    engine = None
    try:
        run([*control, '-l', str(cluster / 'server.log'), '-o',
            f'-h 127.0.0.1 -p {port} -F', '-w', 'start'])
        engine = create_engine(f'postgresql+psycopg://edumind_test@127.0.0.1:{port}/postgres', pool_size=8,
            connect_args={'options': '-c statement_timeout=15000 -c lock_timeout=10000'})
        yield engine
    finally:
        if engine is not None:
            engine.dispose()
        if (data / 'postmaster.pid').exists():
            run([*control, '-m', 'immediate', '-w', 'stop'])


@pytest.fixture
def pg_env(postgres_engine, tmp_path):
    tables = [model.__table__ for model in (User, Document, ProcessingJob, SourceChunk,
        DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2, AIProviderCall,
        AIGenerationRunV2, AIQuizSubmissionV2, LearnerMastery)]
    Base.metadata.create_all(postgres_engine, tables=tables)
    sessions = sessionmaker(postgres_engine, expire_on_commit=False, autoflush=False)
    with sessions() as db:
        user = User(email='isolated@example.test', full_name='Synthetic User', password_hash='unused-test-hash')
        db.add(user)
        db.flush()
        document = Document(owner_id=user.id, original_filename='test.pdf', storage_ref='local:test',
            sha256='a' * 64, status='processed')
        db.add(document)
        db.commit()
        owner_id, doc_id = user.id, document.id
    settings = Settings(_env_file=None, environment='test', llm_mode='real_model',
        openai_api_key='not-a-real-key', llm_model='test-model', bge_model_revision='test-rev',
        ai_v2_preparation_enabled=True, upload_dir=tmp_path, pdf_background_tasks_enabled=False)
    try:
        yield sessions, settings, owner_id, doc_id
    finally:
        Base.metadata.drop_all(postgres_engine, tables=list(reversed(tables)))


def test_postgres_two_workers_cannot_claim_one_job(pg_env):
    sessions, _settings, owner, doc_id = pg_env
    with sessions() as db:
        enqueue(db, db.get(Document, doc_id), owner_id=owner, kind='document_preflight',
            idempotency_key='claim-concurrency')
    barrier = threading.Barrier(2)

    def claim():
        with sessions() as db:
            barrier.wait(timeout=10)
            return claim_next(db, lease_seconds=60)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sum(result is not None for result in results) == 1


def test_postgres_preparation_calls_provider_once_across_workers(pg_env):
    sessions, settings, _owner, doc_id = pg_env
    with sessions() as db:
        db.add(SourceChunk(id='pg-source', document_id=doc_id, text='A class contains methods.',
            page_from=1, page_to=1, chunk_index=0, source_block_ids=['pg-block'], source_spans=[],
            chunker_version='structure-v1', pipeline_version='0.1.0', parser_version='test',
            tokenizer_version='whitespace-v1'))
        db.commit()
    entered, release = threading.Event(), threading.Event()

    def extract(self, request):
        entered.set()
        assert release.wait(timeout=10)
        return self.repository.save(request.identity.cache_key, PreparationOutput(
            identity=request.identity, status='insufficient_knowledge', units=(), evidence=(), provider_runs=()))

    def prepare():
        with sessions() as db:
            document = db.get(Document, doc_id)
            return prepare_document(db, document, settings, expected_sha256=document.sha256)

    with patch('app.services.v2_preparation.KnowledgePreparer.prepare', autospec=True, side_effect=extract) as provider:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(prepare)
            try:
                if not entered.wait(timeout=10):
                    # Surface setup/validation failures from the worker thread.
                    future.result(timeout=1)
                    pytest.fail('Preparation did not reach the provider')
                with pytest.raises(PreparationBusy):
                    prepare()
            finally:
                release.set()
            assert not future.result(timeout=10)['cached']
        assert prepare()['cached']
        assert provider.call_count == 1


def test_postgres_quota_serializes_different_submission_keys(pg_env):
    sessions, _settings, owner, doc_id = pg_env
    barrier = threading.Barrier(2)

    def submit(key):
        with sessions() as db:
            document = db.get(Document, doc_id)
            barrier.wait(timeout=10)
            try:
                enqueue(db, document, owner_id=owner, kind='document_preflight',
                    idempotency_key=key, max_active_jobs=1)
                return 'created'
            except JobLimitExceeded:
                return 'limited'

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ['concurrent-key-one', 'concurrent-key-two'])) == ['created', 'limited']


def test_postgres_concurrent_uploads_share_document_and_job(pg_env):
    sessions, settings, owner, _doc_id = pg_env
    barrier = threading.Barrier(2)

    def submit(_):
        with sessions() as db:
            user = db.get(User, owner)
            barrier.wait(timeout=10)
            return asyncio.run(upload_pdf(BackgroundTasks(),
                UploadFile(filename='same.pdf', file=BytesIO(b'%PDF-1.4\nsynthetic\n%%EOF')),
                user, db, settings, sessions))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, range(2)))
    assert results[0].document_id == results[1].document_id
    assert results[0].job_id == results[1].job_id
    assert sorted(r.duplicate for r in results) == [False, True]
    assert len(list(settings.upload_dir.rglob('*.pdf'))) == 1


def test_postgres_pdf_crash_recovery_and_stale_token(pg_env):
    from app.services.pdf_jobs import heartbeat_pdf
    sessions, _settings, _owner, doc_id = pg_env
    with sessions() as db:
        job = ProcessingJob(document_id=doc_id, diagnostics={})
        db.add(job)
        db.commit()
        first = claim_pdf(db, lease_seconds=60)
        db.get(ProcessingJob, job.id).lease_until = now() - timedelta(seconds=1)
        db.commit()
        second = claim_pdf(db, lease_seconds=60)
        assert first[1] != second[1]
        assert not heartbeat_pdf(db, *first, lease_seconds=60)
        assert heartbeat_pdf(db, *second, lease_seconds=60)


def test_postgres_migration_preserves_existing_pdf_jobs(postgres_engine):
    # A separate schema avoids all application data, even in this disposable server.
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0010_worker_reliability.py'
    spec = spec_from_file_location('worker_migration', path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA migration_test'))
        connection.execute(text('SET LOCAL search_path TO migration_test'))
        connection.execute(text("CREATE TABLE processing_jobs (id varchar(64) primary key, status varchar(32), created_at timestamptz default now())"))
        connection.execute(text("INSERT INTO processing_jobs (id, status) VALUES ('existing-job', 'running')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        row = connection.execute(text("SELECT id, max_attempts, next_attempt_at, lease_token FROM processing_jobs")).one()
        assert row.id == 'existing-job' and row.max_attempts == 3
        assert row.next_attempt_at is not None and row.lease_token is None
        assert connection.scalar(text("SELECT count(*) FROM worker_heartbeats")) == 0
        connection.execute(text('DROP SCHEMA migration_test CASCADE'))


def test_postgres_usage_journal_survives_job_transaction_rollback(pg_env):
    from app.services.provider_usage import usage_scope
    from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call
    from sqlalchemy import select
    sessions, _settings, owner, docid = pg_env
    with sessions() as db:
        job, _ = enqueue(db, db.get(Document, docid), owner_id=owner, kind='document_preflight',
                         idempotency_key='audit-independent-123')
        jobid = job.id
        with usage_scope(sessions, owner_id=owner, document_id=docid, origin='learning_generate', job_id=jobid):
            emit_provider_call(ProviderCallEvent(operation='generate', task='summary', model='offline',
                status='failed', error_code='provider_timeout', latency_ms=12))
        job.status = 'failed'
        db.flush()
        db.rollback()
    with sessions() as db:
        assert db.get(AIJobV2, jobid).status == 'queued'
        event = db.scalar(select(AIProviderCall).where(AIProviderCall.job_id == jobid))
        assert event.error_code == 'provider_timeout' and event.input_tokens is None


def test_postgres_usage_migration_preserves_old_rows(postgres_engine):
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0011_provider_usage.py'
    spec = spec_from_file_location('usage_migration', path)
    migration = module_from_spec(spec); spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA usage_migration_test'))
        connection.execute(text('SET LOCAL search_path TO usage_migration_test'))
        for table in ('users', 'documents', 'ai_jobs_v2'):
            connection.execute(text(f'CREATE TABLE {table} (id varchar(64) primary key)'))
            connection.execute(text(f"INSERT INTO {table} (id) VALUES ('existing')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.scalar(text('SELECT count(*) FROM ai_provider_calls')) == 0
        assert connection.scalar(text("SELECT count(*) FROM ai_jobs_v2 WHERE id='existing'")) == 1
        connection.execute(text('DROP SCHEMA usage_migration_test CASCADE'))


def test_postgres_token_version_migration_preserves_existing_users(postgres_engine):
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0012_user_token_version.py'
    spec = spec_from_file_location('token_version_migration', path)
    migration = module_from_spec(spec); spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA token_migration_test'))
        connection.execute(text('SET LOCAL search_path TO token_migration_test'))
        connection.execute(text('CREATE TABLE users (id varchar(64) primary key)'))
        connection.execute(text("INSERT INTO users (id) VALUES ('existing')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.scalar(text("SELECT token_version FROM users WHERE id='existing'")) == 1
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert connection.scalar(text('SELECT count(*) FROM users')) == 1
        connection.execute(text('DROP SCHEMA token_migration_test CASCADE'))


def test_postgres_v2_duplicate_submissions_apply_one_observation(pg_env):
    from hashlib import sha256
    from sqlalchemy import select
    from app.services.v2_quiz import submit_quiz
    from test_v2_generation_stage3b import sample_output
    sessions, _settings, owner, docid = pg_env
    content = 'A class contains methods.'
    with sessions() as db:
        state=DocumentAIState(document_id=docid,document_hash='a'*64,preparation_key='b'*64,
            contract_version='2.0.0',pipeline_version='2.0.0',status='ready',preparation_json={})
        db.add(state);db.flush()
        job=AIJobV2(owner_id=owner,document_id=docid,request_hash='c'*64,job_type='learning_generate',
            status='completed',progress_percent=100,request_json={'document_sha256':'a'*64,'generation':{
                'document_id':docid,'kind':'mcq','scope':{'kind':'document'},'query':'Classes',
                'count':1,'difficulty':'medium','allow_external_processing':True}})
        db.add(job);db.flush();jobid=job.id
        output=sample_output(docid,'a'*64,kind='mcq')
        question=output.artifact.payload.items[0].model_copy(update={'blueprint_id':'bp-1-unit-one'})
        output=output.model_copy(update={'artifact':output.artifact.model_copy(update={
            'payload':output.artifact.payload.model_copy(update={'items':(question,)})})})
        db.add(AIGenerationRunV2(job_id=jobid,state_id=state.id,artifact_json={'outputs':[output.model_dump(mode='json')]},
            validation_json={'statuses':['accepted']},provider_runs_json=[]))
        db.add(KnowledgeUnitV2(state_id=state.id,unit_id='unit-one',content_hash=sha256(content.encode()).hexdigest(),
            payload_json={'content_sha256':sha256(content.encode()).hexdigest(),'unit':{
                'knowledge_unit_id':'unit-one','concept_id':'class-concept','concept_name':'Class',
                'unit_type':'concept','content':content,'topic':'Classes','difficulty':'medium',
                'evidence_ids':['e1'],'source_chunk_ids':['chunk1'],'document_id':docid,
                'extraction_model':'offline-test','prompt_version':'test','validation_status':'valid'}}))
        db.commit()
    barrier=threading.Barrier(2)
    def submit():
        with sessions() as db:
            job=db.get(AIJobV2,jobid)
            barrier.wait(timeout=10)
            return submit_quiz(db,job,[{'item_id':'q1','selected_option_id':'a'}])
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(submit) for _ in range(2)]
        results=[future.result(timeout=20) for future in futures]
    assert results[0] == results[1] and results[0]['bkt_updated'] is True
    with sessions() as db:
        assert len(db.scalars(select(AIQuizSubmissionV2)).all()) == 1
        state=db.get(LearnerMastery,(owner,'class-concept'))
        assert state.mastery == results[0]['answers'][0]['mastery_next']
