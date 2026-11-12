"""Offline QA API/worker safety tests. No paid provider or production database."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from test_v2_stage3 import v2_env
from test_v2_generation_stage3b import set_ready
from app.core.config import get_settings
from app.main import app
from app.db.models import Document, AIJobV2, AIGenerationRunV2
from app.services.v2_generation import (generate_document, generation_result, public_generation,
                                        GenerationFailure, QA_ABSTENTION)
from app.services.v2_jobs import claim_next, finish
from app.services.v2_retrieval_acl import PGScopedLexicalSearcher
from edumind_ai_core.v2.contracts import (Artifact, Claim, QAPayload, GenerationOutput,
    ValidationResult, QualityScores, GenerationInput, GenerationScope)
from edumind_ai_core.v2.retrieval import HybridContext


def request(doc):
    return GenerationInput(document_id=doc,kind='qa',scope=GenerationScope(kind='document'),
        query='What is supervised learning?',count=1,allow_external_processing=True)


def output(doc, revision, *, abstained=False, accepted=True):
    artifact=Artifact(artifact_id='qa-test',document_id=doc,kind='qa',
        payload=QAPayload(answer='PRIVATE UNTRUSTED ANSWER' if abstained else 'Learning from labelled examples.',abstained=abstained),
        claims=() if abstained else (Claim(claim_id='c1',text='Learning from labelled examples.',evidence_ids=('e1',)),),
        model='offline-test',prompt_version='qa-test',source_document_hash=revision)
    validation=ValidationResult(artifact_id=artifact.artifact_id,status='accepted' if accepted else 'needs_review',
        dqs=1 if accepted and not abstained else None,
        scores=QualityScores(grounding=1,correctness=1,coverage=1,clarity=1,pedagogy=1,relevance=1,diversity=1) if accepted and not abstained else None,
        reason_codes=('insufficient_evidence_abstention',) if abstained else () if accepted else ('semantic_review_failed',))
    return GenerationOutput(artifact=artifact,validation=validation,provider_runs=())


def setup(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=settings.model_copy(update={'ai_v2_generation_enabled':True,'ai_v2_qa_enabled':True})
    app.dependency_overrides[get_settings]=lambda:enabled
    with factory() as db: set_ready(db,doc)
    return enabled


def test_qa_submission_scope_question_consent_readiness_and_idempotency(v2_env):
    c,factory,settings,alice,bob,doc,other=v2_env
    setup(v2_env)
    route=f'/api/v1/pipeline-v2/documents/{doc}/jobs'
    body={'job_type':'learning_generate','generation_kind':'qa','question':' What is learning? ', 'allow_external_processing':True}
    assert c.post(route,headers=bob,json=body).status_code==404
    assert c.post(route,headers=alice,json={**body,'allow_external_processing':False}).status_code==403
    assert c.post(route,headers=alice,json={**body,'question':'  '}).status_code==422
    assert c.post(route,headers=alice,json={**body,'question':'x'*1001}).status_code==422
    assert c.post(route,headers=alice,json=body).status_code==503
    with patch('app.api.v1.endpoints.pipeline_v2.qa_configuration_ready',return_value=True), \
         patch('app.api.v1.endpoints.pipeline_v2.worker_active',return_value=True):
        assert c.post(route,headers=alice,json={**body,'count':2}).status_code==422
        assert c.post(route,headers=alice,json={**body,'generation_kind':'summary'}).status_code==422
        first=c.post(route,headers=alice,json=body)
        assert first.status_code==202,first.text
        same=c.post(route,headers=alice,json={**body,'question':'What is learning?'})
        assert same.json()['id']==first.json()['id'] and not same.json()['created']
        assert c.post(route,headers=alice,json={**body,'question':'Another question?'}).status_code==409
        second=c.post(route,headers={**alice,'Idempotency-Key':'qa-another-query-123'},json={**body,'question':'Another question?'})
        assert second.status_code==202 and second.json()['id']!=first.json()['id']
    assert c.get('/api/v1/pipeline-v2/jobs/'+first.json()['id'],headers=bob).status_code==404
    with factory() as db:
        assert db.get(AIJobV2,first.json()['id']).request_json['generation']['query']=='What is learning?'


@pytest.mark.parametrize('abstained,accepted',[(False,True),(False,False),(True,True)])
def test_qa_worker_passes_context_persists_metadata_and_publishes_safe_result(v2_env,abstained,accepted):
    c,factory,settings,alice,bob,doc,other=v2_env
    enabled=setup(v2_env)
    with factory() as db:
        document=db.get(Document,doc)
        job=AIJobV2(owner_id=document.owner_id,document_id=doc,job_type='learning_generate',
            request_hash='a'*64,status='queued',request_json={'document_sha256':document.sha256,
                'allow_external_processing':True,'generation':request(doc).model_dump(mode='json')})
        db.add(job);db.commit();jobid=job.id
        _,token=claim_next(db,lease_seconds=120)
        generated=output(doc,document.sha256,abstained=abstained,accepted=accepted)
        context=HybridContext(query=request(doc).query,task='qa',passages=(),status='insufficient_context',
            token_count=0,tokenizer_model='offline-test',embedding_revision='test',lexical_revision='test',
            reranker_revision='test',source_revision=document.sha256)
        from unittest.mock import Mock
        generator=SimpleNamespace(generate=Mock(return_value=generated),counters={'qa':object()})
        retriever=SimpleNamespace(retrieve=lambda *a,**kw:context)
        with patch('app.services.v2_generation.load_generation_sources',return_value=(object(),())):
            result=generate_document(db,document,enabled,job_id=jobid,lease_token=token,
                expected_sha256=document.sha256,generator=generator,retriever=retriever)
        assert generator.generate.call_args.kwargs['context'] is context
        assert result['accepted']==int(accepted and not abstained)
        assert result['abstained']==abstained
        assert finish(db,jobid,token,result=result)=='completed'
        run=db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id==jobid))
        assert run.validation_json['retrieval']['status']=='insufficient_context'
        assert 'query' not in run.validation_json['retrieval']
        # Recovered output must never load models or repeat a paid call.
        job=db.get(AIJobV2,jobid)
        public=public_generation(db,job)
        assert public['accepted']==int(accepted and not abstained)
        if abstained:
            assert public['abstained'] and public['missing']==1
            assert public['artifacts'][0]['payload']['answer']==QA_ABSTENTION
            assert 'PRIVATE UNTRUSTED' not in str(public)
        elif not accepted:
            assert public['artifacts']==[]
        document.sha256='c'*64;db.commit()
        assert public_generation(db,job)['status']=='stale'


def test_abstention_cannot_bypass_quality_with_forged_reason():
    item=output('doc','a'*64,abstained=True)
    item=item.model_copy(update={'validation':item.validation.model_copy(update={'reason_codes':('some_reason',)})})
    with pytest.raises(GenerationFailure,match='invalid_accepted_quality_report'):
        generation_result(request('doc'),[item],document_hash='a'*64)


def test_lexical_filters_revision_and_prepared_chunks_before_limit(v2_env):
    _,factory,_,_,_,doc,_=v2_env
    with factory() as db:
        document=db.get(Document,doc)
        search=PGScopedLexicalSearcher(db,owner_id=document.owner_id,metadata=None,
            source_revision=document.sha256,source_chunk_ids=('allowed-prepared-chunk',))
        sql=str(search._statement('learning',[doc],20).compile(dialect=postgresql.dialect(),compile_kwargs={'literal_binds':True}))
        assert document.owner_id in sql and document.sha256 in sql and 'allowed-prepared-chunk' in sql
        assert sql.index('allowed-prepared-chunk')<sql.index('LIMIT')
