"""Stage 3B API / worker / accepted-only serialization tests (offline)."""
from unittest.mock import patch
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from test_v2_stage3 import v2_env  # same owner-scoped, SQLite test environment
from app.core.config import get_settings
from app.db.models import (Document, DocumentAIState, AIJobV2, AIGenerationRunV2)
from app.main import app
from app.services.v2_generation import generate_document, public_generation, GenerationFailure
from app.services.v2_jobs import claim_next, finish
from app.workers.v2 import execute_one
from edumind_ai_core.v2.contracts import (Artifact, ChapterSummary, Claim, GenerationOutput,
    MCQItem, MCQOption, MCQPayload, SummaryPayload, ValidationResult, QualityScores)


def set_ready(db, docid):
    doc=db.get(Document,docid)
    state=DocumentAIState(document_id=doc.id,document_hash=doc.sha256,
        preparation_key='b'*64,contract_version='2.0.0',pipeline_version='2.0.0',status='ready',
        preparation_json={})
    db.add(state); db.commit();db.refresh(state)
    return state


def sample_output(docid,doc_hash,*,kind='summary',accepted=True):
    claims=(Claim(claim_id='c1',text='A class contains methods.', evidence_ids=('e1',)),)
    if kind=='summary':
        payload=SummaryPayload(title='Classes',outline=('Structure',),
              chapters=(ChapterSummary(chapter='Structure',text='A class contains methods.',claim_ids=('c1',)),),
              display_content='A class contains methods.')
    else:
        payload=MCQPayload(items=(MCQItem(item_id='q1',blueprint_id='bp1',question='What is a class?',
                 options=(MCQOption(option_id='a',text='Structure'),MCQOption(option_id='b',text='Actor'),
                          MCQOption(option_id='c',text='Thread'),MCQOption(option_id='d',text='Cable')),
                 correct_option_id='a',explanation='A class defines structure and behavior.',
                 difficulty='medium',cognitive_level='remember',claim_ids=('c1',)),))
    artifact=Artifact(artifact_id='artifact-test',document_id=docid,kind=kind,
               payload=payload,claims=claims,model='offline-test',prompt_version='v2-test',
               source_document_hash=doc_hash)
    return GenerationOutput(artifact=artifact,validation=ValidationResult(
               artifact_id=artifact.artifact_id,status='accepted' if accepted else 'needs_review',
               dqs=1.0 if accepted else None,
               scores=QualityScores(grounding=1,correctness=1,coverage=1,clarity=1,pedagogy=1,relevance=1,diversity=1) if accepted else None,
               reason_codes=() if accepted else ('semantic_review_unavailable',)),provider_runs=())


def enable_generation(settings):
    replacement=settings.model_copy(update={'ai_v2_generation_enabled':True})
    app.dependency_overrides[get_settings]=lambda:replacement
    return replacement


def test_stage3b_generation_disabled_default_and_requires_preparation(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    url=f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    body={'job_type':'learning_generate','generation_kind':'summary', 'allow_external_processing':True}
    assert c.post(url,headers=alice,json=body).status_code==503
    enable_generation(settings)
    assert c.post(url,headers=alice,json=body).status_code==409
    assert c.post(url,headers=bob,json=body).status_code==404
    assert c.post(f'/api/v1/pipeline-v2/documents/{other}/jobs',headers=alice,json=body).status_code==404


def test_generation_consent_validations_idempotency(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enable_generation(settings)
    with factory() as db: set_ready(db,doc)
    url=f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    body={'job_type':'learning_generate','generation_kind':'summary','allow_external_processing':True}
    assert c.post(url,headers=alice,json={**body,'allow_external_processing':False}).status_code==403
    assert c.post(url,headers=alice,json={**body,'count':2}).status_code==422
    assert c.post(url,headers=alice,json={**body,'generation_kind':'mcq','count':8}).status_code==422
    assert c.post(url,headers=alice,json={**body,'generation_kind':'qa'}).status_code==422
    r=c.post(url,headers=alice,json=body)
    assert r.status_code==202,r.text
    assert r.json()['created']
    r2=c.post(url,headers=alice,json=body)
    assert r2.status_code==202 and not r2.json()['created']
    assert r2.json()['id']==r.json()['id']
    assert c.post(url,headers=alice,json={**body,'generation_kind':'mindmap'}).status_code==409
    assert c.get('/api/v1/pipeline-v2/jobs/'+r.json()['id']+'/artifacts',headers=bob).status_code==404
    assert c.get('/api/v1/pipeline-v2/jobs/'+r.json()['id']+'/artifacts',headers=alice).json()['artifacts']==[]


def test_worker_dispatch_generation_without_real_model(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=enable_generation(settings)
    with factory() as db: set_ready(db,doc)
    response=c.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs',headers=alice,json={
        'job_type':'learning_generate','generation_kind':'flashcard','count':3,'allow_external_processing':True})
    assert response.status_code==202
    with patch('app.workers.v2.generate_document',return_value={
        'artifact_type':'flashcard','requested':3,'accepted':0,'review_required':1,'missing':0}) as fake:
        assert execute_one(factory,enabled)
        assert fake.call_count == 1
    response=c.get('/api/v1/pipeline-v2/jobs/'+response.json()['id'],headers=alice)
    assert response.json()['status']=='completed'
    assert response.json()['result']['accepted']==0
    assert 'payload' not in response.text


def test_generation_run_persists_quality_and_hides_unaccepted_payload(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=enable_generation(settings)
    with factory() as db: state=set_ready(db,doc)
    endpoint=f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    request={'job_type':'learning_generate','generation_kind':'summary','allow_external_processing':True}
    created=c.post(endpoint,headers=alice,json=request).json()
    jobid=created['id']
    with factory() as db:
        _job,token=claim_next(db,lease_seconds=120)
        document=db.get(Document,doc)
        output=sample_output(doc,document.sha256,accepted=False)
        fake=type('Generator',(),{'generate':lambda self,*a,**kw:output})()
        with patch('app.services.v2_generation.load_generation_sources',return_value=(object(),())):
            result=generate_document(db,document,enabled,job_id=jobid,lease_token=token,
                              expected_sha256=document.sha256,generator=fake)
        assert result['accepted']==0 and result['review_required']==1
        assert finish(db,jobid,token,result=result)=='completed'
    response=c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=alice)
    assert response.json()['artifacts']==[] and response.json()['accepted']==0
    with factory() as db:
        run=db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id==jobid))
        assert run.validation_json['statuses']==['needs_review']
        assert run.artifact_json['outputs'][0]['artifact']['payload']['kind']=='summary'
    assert c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=bob).status_code==404


def test_accepted_mcq_student_view_never_leaks_key(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=enable_generation(settings)
    with factory() as db:
        state=set_ready(db,doc)
        document=db.get(Document,doc)
        job=AIJobV2(owner_id=document.owner_id,document_id=doc,
            request_hash=sha256(b'test-mcq').hexdigest(),job_type='learning_generate',
            status='completed',progress_percent=100,
            request_json={'document_sha256':document.sha256})
        db.add(job);db.flush()
        accepted=sample_output(doc,document.sha256,kind='mcq')
        db.add(AIGenerationRunV2(job_id=job.id,state_id=state.id,
               artifact_json={'outputs':[accepted.model_dump(mode='json')]},
               validation_json={'statuses':['accepted']},provider_runs_json=[]))
        jobid=job.id
        db.commit()
    r=c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=alice)
    assert r.status_code==200 and r.json()['accepted']==1
    assert r.json()['artifacts'][0]['kind']=='mcq'
    assert 'correct_option_id' not in r.text
    assert 'explanation' not in r.text
    assert 'claim_ids' not in r.text
    assert c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=bob).status_code==404


def test_stale_doc_and_lost_lease_do_not_expose_generation(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=enable_generation(settings)
    with factory() as db:
        state=set_ready(db,doc)
        d=db.get(Document,doc)
        job=AIJobV2(owner_id=d.owner_id,document_id=doc,
               request_hash=sha256(b'stale-mcq').hexdigest(),job_type='learning_generate',
               status='completed',progress_percent=100,
               request_json={'document_sha256':d.sha256})
        db.add(job);db.flush()
        db.add(AIGenerationRunV2(job_id=job.id,state_id=state.id,
               artifact_json={'outputs':[sample_output(doc,d.sha256).model_dump(mode='json')]},
               validation_json={'statuses':['accepted']},provider_runs_json=[]))
        db.commit(); jobid=job.id
        d.sha256='a'*64
        db.commit()
    assert c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=alice).json()['artifacts']==[]


def test_invalid_claimed_acceptance_cannot_be_published(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enable_generation(settings)
    with factory() as db:
        state=set_ready(db,doc)
        document=db.get(Document,doc)
        job=AIJobV2(owner_id=document.owner_id,document_id=doc,
            request_hash=sha256(b'invalid-accepted').hexdigest(),job_type='learning_generate',
            status='completed',progress_percent=100,request_json={'document_sha256':document.sha256})
        db.add(job);db.flush()
        accepted=sample_output(doc,document.sha256)
        forged=accepted.model_copy(update={'validation':ValidationResult(
            artifact_id=accepted.artifact.artifact_id,status='accepted',dqs=None,scores=None)})
        db.add(AIGenerationRunV2(job_id=job.id,state_id=state.id,
            artifact_json={'outputs':[forged.model_dump(mode='json')]},
            validation_json={'statuses':['accepted']},provider_runs_json=[]))
        jobid=job.id;db.commit()
    response=c.get('/api/v1/pipeline-v2/jobs/'+jobid+'/artifacts',headers=alice)
    assert response.status_code==200 and response.json()['artifacts']==[]


def queued_summary(v2_env):
    client, factory, settings, alice, _bob, doc, _other = v2_env
    enabled = enable_generation(settings)
    with factory() as db:
        set_ready(db, doc)
    response = client.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs', headers=alice,
        json={'job_type': 'learning_generate', 'generation_kind': 'summary',
              'allow_external_processing': True})
    assert response.status_code == 202, response.text
    return response.json()['id'], enabled


def test_worker_crash_before_finish_rolls_back_generation_run(v2_env):
    _client, factory, _settings, _alice, _bob, doc, _other = v2_env
    jobid, enabled = queued_summary(v2_env)
    with factory() as db:
        output = sample_output(doc, db.get(Document, doc).sha256)
    fake = SimpleNamespace(generate=lambda *a, **kw: output)
    with patch('app.services.v2_generation.load_generation_sources', return_value=(object(), ())), \
         patch('app.services.v2_generation._real_generator', return_value=fake), \
         patch('app.workers.v2.finish', side_effect=SystemExit('simulated process exit')):
        with pytest.raises(SystemExit):
            execute_one(factory, enabled)
    with factory() as db:
        assert db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == jobid)) is None
        assert db.get(AIJobV2, jobid).status == 'running'


@pytest.mark.parametrize('accepted', [True, False])
def test_legacy_run_is_recovered_without_another_provider_call(v2_env, accepted):
    client, factory, _settings, alice, _bob, doc, _other = v2_env
    jobid, enabled = queued_summary(v2_env)
    with factory() as db:
        claim_next(db, lease_seconds=120)
        state = db.scalar(select(DocumentAIState).where(DocumentAIState.document_id == doc))
        output = sample_output(doc, db.get(Document, doc).sha256, accepted=accepted)
        db.add(AIGenerationRunV2(job_id=jobid, state_id=state.id,
            artifact_json={'outputs': [output.model_dump(mode='json')]},
            validation_json={}, provider_runs_json=[]))
        db.get(AIJobV2, jobid).lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    with patch('app.services.v2_generation._real_generator', side_effect=AssertionError('paid call repeated')):
        assert execute_one(factory, enabled)
    job = client.get(f'/api/v1/pipeline-v2/jobs/{jobid}', headers=alice).json()
    assert job['status'] == 'completed'
    assert job['result']['accepted'] == int(accepted)
    artifacts = client.get(f'/api/v1/pipeline-v2/jobs/{jobid}/artifacts', headers=alice).json()
    assert artifacts['accepted'] == int(accepted)


@pytest.mark.parametrize('loss', ['cancel', 'reclaim', 'expire'])
def test_generation_losing_lease_during_provider_cannot_persist(v2_env, loss):
    client, factory, _settings, alice, _bob, doc, _other = v2_env
    jobid, enabled = queued_summary(v2_env)
    with factory() as db:
        _, token = claim_next(db, lease_seconds=120)
        document = db.get(Document, doc)
        output = sample_output(doc, document.sha256)

        def provider(*a, **kw):
            with factory() as other_db:
                job = other_db.get(AIJobV2, jobid)
                if loss == 'cancel':
                    job.cancel_requested = True
                elif loss == 'reclaim':
                    job.lease_token = 'new-worker-token'
                else:
                    job.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
                other_db.commit()
            return output

        with patch('app.services.v2_generation.load_generation_sources', return_value=(object(), ())):
            with pytest.raises(GenerationFailure, match='job_cancelled_or_lease_lost'):
                generate_document(db, document, enabled, job_id=jobid, lease_token=token,
                    expected_sha256=document.sha256, generator=SimpleNamespace(generate=provider))
    with factory() as db:
        assert db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == jobid)) is None
    assert client.get(f'/api/v1/pipeline-v2/jobs/{jobid}/artifacts', headers=alice).json()['artifacts'] == []


def test_learning_model_is_used_without_changing_extraction_model(v2_env):
    from app.services.v2_generation import _real_generator
    settings = v2_env[2].model_copy(update={'learning_llm_model': 'learning-model'})
    service = _real_generator(settings)
    assert service.profiles['summary'].model == 'learning-model'
    assert service.profiles['critic'].model == settings.review_llm_model
    assert service.profiles['extraction'].model == settings.llm_model


def test_mcq_persists_batch_calls_once_including_rejected_attempts(v2_env):
    from edumind_ai_core.providers.base import ProviderMetadata
    client, factory, settings, alice, _bob, doc, _other = v2_env
    enabled = enable_generation(settings)
    with factory() as db:
        set_ready(db, doc)
    response = client.post(f'/api/v1/pipeline-v2/documents/{doc}/jobs', headers=alice,
        json={'job_type': 'learning_generate', 'generation_kind': 'mcq', 'count': 2,
              'allow_external_processing': True})
    assert response.status_code == 202
    jobid = response.json()['id']
    runs = tuple(ProviderMetadata(model='offline', mode='fixture_test', prompt_version='test',
        latency_ms=1, provider_response_id=f'call-{i}') for i in range(4))
    with factory() as db:
        _, token = claim_next(db, lease_seconds=120)
        document = db.get(Document, doc)
        output = sample_output(doc, document.sha256, kind='mcq')
        batch = SimpleNamespace(accepted=(output,), missing_blueprint_ids=('bp-missing',), provider_runs=runs)
        with patch('app.services.v2_generation.load_generation_sources', return_value=(object(), ())):
            result = generate_document(db, document, enabled, job_id=jobid, lease_token=token,
                expected_sha256=document.sha256,
                generator=SimpleNamespace(generate_mcq_batch=lambda *a, **kw: batch))
        assert finish(db, jobid, token, result=result) == 'completed'
    with factory() as db:
        run = db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == jobid))
        assert [r['provider_response_id'] for r in run.provider_runs_json] == [f'call-{i}' for i in range(4)]
        assert run.validation_json['accepted'] == 1
        assert run.validation_json['missing'] == 1


@pytest.mark.parametrize('foreign', [False, True])
def test_source_page_links_are_taken_only_from_owned_preparation_evidence(v2_env, foreign):
    from edumind_ai_core.contracts.knowledge import EvidenceReference
    from edumind_ai_core.v2.contracts import V2Evidence
    from app.db.models import EvidenceReferenceV2
    client, factory, _settings, alice, _bob, doc, other = v2_env
    jobid, enabled = queued_summary(v2_env)
    quote = 'A class contains methods.'
    with factory() as db:
        state = db.scalar(select(DocumentAIState).where(DocumentAIState.document_id == doc))
        document = db.get(Document, doc)
        document.page_count = 3
        reference = EvidenceReference(evidence_id='e1', document_id=other if foreign else doc,
            source_chunk_id='source-1', quote=quote, page_from=2, page_to=2,
            chunk_start=0, chunk_end=len(quote), claim_status='supported_claim', support_method='exact_extractive')
        wrapped = V2Evidence(reference=reference, quote_sha256=sha256(quote.encode()).hexdigest())
        db.add(EvidenceReferenceV2(state_id=state.id, evidence_id='e1', quote_hash=wrapped.quote_sha256,
            payload_json=wrapped.model_dump(mode='json')))
        _, token = claim_next(db, lease_seconds=120)
        db.commit()
        output = sample_output(doc, document.sha256)
        fake = SimpleNamespace(generate=lambda *a, **kw: output)
        with patch('app.services.v2_generation.load_generation_sources', return_value=(object(), ())):
            result = generate_document(db, document, enabled, job_id=jobid, lease_token=token,
                expected_sha256=document.sha256, generator=fake)
        finish(db, jobid, token, result=result)
    response = client.get(f'/api/v1/pipeline-v2/jobs/{jobid}/artifacts', headers=alice)
    assert response.status_code == 200
    expected = [] if foreign else [{'page_from': 2, 'page_to': 2}]
    assert response.json()['artifacts'][0]['source_pages'] == expected
    assert 'quote_sha256' not in response.text and 'source_chunk_id' not in response.text


def test_public_quality_never_returns_raw_critic_text_or_claim_ids():
    from app.services.v2_generation import public_quality
    report = public_quality({'statuses': ['needs_review', 'rejected'],
        'reason_codes': ['claim_unsupported:private-claim', 'private provider response with answer key']})
    assert report['needs_review_candidates'] == report['rejected_candidates'] == 1
    assert report['reasons'][0]['code'] == 'claim_unsupported'
    assert 'private' not in str(report)


def test_accepted_quality_success_codes_do_not_become_review_warnings():
    from app.services.v2_generation import public_quality
    accepted = public_quality({'statuses': ['accepted'],
        'reason_codes': ['quality_passed', 'all_claims_supported:private-claim']})
    assert accepted == {'needs_review_candidates': 0, 'rejected_candidates': 0, 'reasons': []}
    pending = public_quality({'statuses': ['accepted', 'needs_review'],
        'reason_codes': ['new_private_review_detail']})
    assert pending['needs_review_candidates'] == 1
    assert pending['reasons'][0]['code'] == 'quality_review_required'
    assert 'private' not in str(pending)
