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
    KnowledgeUnitV2, ProcessingJob, SourceChunk, User, AIProviderCall, AIGenerationRunV2, AIQuizSubmissionV2,
    ContentReview, LearningArtifact, CommunitySet, CommunityStudy, CommunityVote, DocumentPage)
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
    tables = [model.__table__ for model in (User, Document, DocumentPage, ProcessingJob, SourceChunk,
        DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2, AIProviderCall,
        AIGenerationRunV2, AIQuizSubmissionV2, LearnerMastery, LearningArtifact, ContentReview,
        CommunitySet, CommunityStudy, CommunityVote)]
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


def test_postgres_llm_cache_migration_preserves_artifacts_and_usage(postgres_engine):
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0013_llm_context_cache.py'
    spec = spec_from_file_location('context_cache_migration', path)
    migration = module_from_spec(spec); spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA context_cache_migration_test'))
        connection.execute(text('SET LOCAL search_path TO context_cache_migration_test'))
        connection.execute(text('CREATE TABLE learning_artifacts (id varchar(64) primary key, document_id varchar(64))'))
        connection.execute(text('CREATE TABLE ai_generation_runs_v2 (id varchar(64) primary key)'))
        connection.execute(text('CREATE TABLE ai_provider_calls (id varchar(32) primary key, task varchar(128))'))
        connection.execute(text("INSERT INTO learning_artifacts VALUES ('old-artifact','document')"))
        connection.execute(text("INSERT INTO ai_generation_runs_v2 VALUES ('old-run')"))
        connection.execute(text("INSERT INTO ai_provider_calls VALUES ('old-call','knowledge_extract')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.scalar(text('SELECT context_hash FROM learning_artifacts')) is None
        row=connection.execute(text('SELECT task_type, cache_hit FROM ai_provider_calls')).one()
        assert row.task_type == 'knowledge_extract' and row.cache_hit is False
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert connection.scalar(text('SELECT count(*) FROM learning_artifacts')) == 1
        assert connection.scalar(text('SELECT count(*) FROM ai_generation_runs_v2')) == 1
        assert connection.scalar(text('SELECT count(*) FROM ai_provider_calls')) == 1
        connection.execute(text('DROP SCHEMA context_cache_migration_test CASCADE'))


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


def test_postgres_review_migration_keeps_existing_learning_data(postgres_engine):
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0014_content_reviews.py'
    spec = spec_from_file_location('content_review_migration', path)
    migration = module_from_spec(spec); spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA review_migration_test'))
        connection.execute(text('SET LOCAL search_path TO review_migration_test'))
        for table in ('users','documents','learning_artifacts'):
            connection.execute(text(f'CREATE TABLE {table} (id varchar(64) primary key)'))
            connection.execute(text(f"INSERT INTO {table} VALUES ('existing')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.scalar(text('SELECT count(*) FROM content_reviews')) == 0
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert connection.scalar(text('SELECT count(*) FROM learning_artifacts')) == 1
        connection.execute(text('DROP SCHEMA review_migration_test CASCADE'))


def test_postgres_concurrent_moderators_publish_unique_note_versions(pg_env):
    from app.services.content_review import moderate, revision
    from app.schemas.content_review import ReviewDecision
    from sqlalchemy import select
    sessions, _settings, owner, docid = pg_env
    content='Router connects networks.'
    with sessions() as db:
        admins=[User(email=f'moderator-{i}@test.invalid',full_name='Reviewer',password_hash='unused',role='admin') for i in range(2)]
        db.add_all(admins)
        db.add(SourceChunk(id='review-source',document_id=docid,text=content,page_from=1,page_to=1,
            source_block_ids=['review-block'],source_spans=[],pipeline_version='0.1.0',parser_version='test',
            chunker_version='test',tokenizer_version='whitespace-v1'))
        artifact=LearningArtifact(document_id=docid,candidate_id='review-candidate',artifact_type='flashcard',
            mode='real_model',validation_status='accepted',topic='Networks',query='Router',
            candidate_json={'payload':{'kind':'flashcard','front':'Router?','back':content}},quality_json={
                'source_revision_sha256':'a'*64,'evidence_ids':['e1'],'source_references':[{
                    'evidence_id':'e1','document_id':docid,'source_chunk_id':'review-source','quote':content,
                    'chunk_start':0,'chunk_end':len(content),'page_from':1,'page_to':1}]})
        db.add(artifact);db.flush()
        expected=revision(db.get(Document,docid),artifact)
        rows=[ContentReview(document_id=docid,artifact_id=artifact.id,reporter_id=owner,
            client_request_id=f'pg-review-key-{i}',source_revision='a'*64,target_revision=expected,
            reason='knowledge_error',suggestion='Please verify this explanation.') for i in range(2)]
        db.add_all(rows);db.commit()
        ids=[row.id for row in rows];admin_ids=[user.id for user in admins];artifact_id=artifact.id
    barrier=threading.Barrier(2)
    def publish(i):
        with sessions() as db:
            moderator=db.get(User,admin_ids[i])
            barrier.wait(timeout=10)
            return moderate(db,moderator,ids[i],ReviewDecision(decision='verified',
                note=f'Verified correction note number {i}.',expected_revision=expected))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(publish,range(2)))
    assert sorted(row['published_version'] for row in results)==[1,2]
    with sessions() as db:
        assert db.get(LearningArtifact,artifact_id).validation_status=='accepted'
        assert len(db.scalars(select(ContentReview).where(ContentReview.status=='verified')).all())==2
def test_postgres_community_migration_is_reversible_and_preserves_private_documents(postgres_engine):
    path = Path(__file__).resolve().parents[2] / 'database/migrations/versions/0015_community_library.py'
    spec = spec_from_file_location('community_migration', path)
    migration = module_from_spec(spec); spec.loader.exec_module(migration)
    with postgres_engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA community_migration_test'))
        connection.execute(text('SET LOCAL search_path TO community_migration_test'))
        connection.execute(text('CREATE TABLE users (id varchar(64) primary key)'))
        connection.execute(text('CREATE TABLE documents (id varchar(64) primary key, storage_ref text)'))
        connection.execute(text("INSERT INTO users VALUES ('test-owner')"))
        connection.execute(text("INSERT INTO documents VALUES ('private-doc', 'private:path')"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
            connection.execute(text("INSERT INTO community_sets (id, owner_id, document_id, title, source_revisions, snapshot_json) VALUES ('shared', 'test-owner', 'private-doc', 'Shared title', '{}'::jsonb, '{}'::jsonb)"))
            connection.execute(text("INSERT INTO community_votes VALUES ('shared', 'test-owner')"))
            connection.execute(text("INSERT INTO community_studies (set_id, user_id) VALUES ('shared', 'test-owner')"))
            connection.execute(text("DELETE FROM community_sets WHERE id='shared'"))
            assert connection.scalar(text('SELECT count(*) FROM community_votes')) == 0
            assert connection.scalar(text('SELECT count(*) FROM community_studies')) == 0
            migration.downgrade()
        assert connection.scalar(text("SELECT storage_ref FROM documents WHERE id='private-doc'")) == 'private:path'
        connection.execute(text('DROP SCHEMA community_migration_test CASCADE'))


def test_postgres_concurrent_shared_study_receipts_count_one_learner_once(pg_env):
    from app.services.community import record_study, get_set
    sessions, _, owner, document_id = pg_env
    with sessions() as db:
        learner = User(email='community-learner@example.test', full_name='Synthetic Learner', password_hash='unused')
        db.add(learner); db.flush(); learner_id = learner.id
        publication = CommunitySet(owner_id=owner, document_id=document_id, title='Synthetic set',
            source_revisions={}, snapshot_json={"flashcards": [], "questions": [], "verified_notes": 0})
        db.add(publication); db.commit(); set_id = publication.id
    def submit():
        with sessions() as db:
            row = get_set(db, set_id, lock=True)
            record_study(db, row, learner_id); db.commit()
    # Isolate row-lock/idempotency behavior from the evidence tests in test_advanced_product.
    with patch('app.services.community.current_artifacts', return_value=[]):
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: submit(), range(2)))
    with sessions() as db:
        assert len(db.query(CommunityStudy).filter_by(set_id=set_id, user_id=learner_id).all()) == 1
