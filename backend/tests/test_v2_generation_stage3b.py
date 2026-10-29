"""Stage 3B API / worker / accepted-only serialization tests (offline)."""
from unittest.mock import patch
from hashlib import sha256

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
