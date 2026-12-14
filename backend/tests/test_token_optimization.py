"""Offline context admission, compact references, cache isolation and routing."""
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock, patch
import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from test_learning import sample, body, index
from test_v2_stage3 import v2_env
from app.core.config import Settings
from app.db.models import AIProviderCall, Document, LearningArtifact, SourceChunk as DBChunk, DocumentAIState
from app.schemas.learning import GenerateLearningRequest
from app.services.artifact_cache import context_cache_key
from app.services.compact_prompt import CompactTaskProvider, compact_knowledge_request
from app.services.context_budget import budget_prepared, budget_rag, token_upper_bound
from app.services.learning import prepared_knowledge
from app.services.llm_provider import get_llm_provider
from app.services.provider_usage import record_cache_hit, usage_scope
from app.services.ai_usage_report import build_report
from app.services.retrieval_pg import chunk_from_db
from app.services.v2_preparation import PostgresPreparationRepository
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.retrieval import EmbeddingMetadata, RetrievalHit, RAGContext
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService, ExtractionPromptBuilder
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.v2.contracts import (Claim, GenerationInput, PreparationIdentity,
    PreparationOutput, V2Evidence, V2KnowledgeUnit)


def chunks_and_prepared(count=1, *, docid='doc', model='extract-model', revision='bge-test', chunks=None):
    chunks = chunks or tuple(SourceChunk(chunk_id=f'chunk-{i}', document_id=docid,
        text=f'Concept {i} describes network component {i}.',page_from=1,page_to=1,
        source_block_ids=(f'block-{i}',)) for i in range(count))
    extracted = KnowledgeExtractionService(FixtureLLMProvider()).extract(chunks,
        permission_status={docid:'permitted'},topic='Networks')
    identity=PreparationIdentity(document_id=docid,document_hash='a'*64,chunking_version=chunks[0].chunker_version,
        embedding_revision=revision,extraction_model=model,extraction_prompt_version=ExtractionPromptBuilder.version)
    prepared=PreparationOutput(identity=identity,status='ready',provider_runs=(),
        units=tuple(V2KnowledgeUnit(unit=unit.model_copy(update={'pipeline_version':identity.pipeline_version,
            'extraction_model':model,'prompt_version':identity.extraction_prompt_version}),
            content_sha256=sha256(unit.content.encode()).hexdigest()) for unit in extracted.units),
        evidence=tuple(V2Evidence(reference=ref,quote_sha256=sha256(ref.quote.encode()).hexdigest()) for ref in extracted.evidence))
    return chunks, prepared


def request_for(prepared,kind='mcq',count=1):
    return GenerationInput(document_id=prepared.identity.document_id,kind=kind,
        scope={'kind':'document'},query='Network concepts',count=count,allow_external_processing=True)


def test_rag_budget_deduplicates_whole_chunks_without_altering_offsets():
    chunks,_=chunks_and_prepared(3)
    duplicate=chunks[0].model_copy(update={'chunk_id':'duplicate'})
    metadata=EmbeddingMetadata(model_id='fixture',model_revision='test',dimension=1024,
        normalized=True,metric='cosine',mode='fixture_test')
    hits=tuple(RetrievalHit(chunk=c,similarity_score=.8,retrieval_rank=i+1,embedding_metadata=metadata) for i,c in enumerate((*chunks,duplicate)))
    context=RAGContext(query_id='query',query='Networks',status='ready',passages=hits,
        token_count=sum(c.token_count for c in (*chunks,duplicate)),embedding_metadata=metadata)
    bounded=budget_rag(context,600)
    assert 0 < len(bounded.passages) < len(context.passages)
    assert len({hit.text for hit in bounded.passages}) == len(bounded.passages)
    assert sum(token_upper_bound({'chunk_id':h.chunk_id,'text':h.text}) for h in bounded.passages) <= 600
    assert all(hit.chunk.text == chunks[int(hit.chunk_id.split('-')[1])].text for hit in bounded.passages)
    assert len(context.passages)==4


def test_prepared_budget_keeps_validated_knowledge_and_never_truncates_full_summary():
    chunks,prepared=chunks_and_prepared(4)
    request=request_for(prepared)
    bounded,sources=budget_prepared(prepared,chunks,request,1500)
    assert 0 < len(bounded.units) < len(prepared.units)
    assert all(unit.unit.source_chunk_ids[0] in {chunk.chunk_id for chunk in sources} for unit in bounded.units)
    with pytest.raises(AICoreError) as error:
        budget_prepared(prepared,chunks,request_for(prepared,'summary'),1500)
    assert error.value.error.code=='context_budget_exceeded'
    with pytest.raises(AICoreError): budget_prepared(prepared,chunks,request_for(prepared,count=4),500)


def compact_request(prepared):
    return LLMRequest(task='v2_mcq',system_instruction='Ground claims in supplied units.',
        user_data={'units':[unit.unit.model_dump(mode='json') for unit in prepared.units],
                   'evidence':[ref.reference.model_dump(mode='json') for ref in prepared.evidence]},
        response_schema={'$defs':{'Claim':Claim.model_json_schema()}},prompt_version='test')


def test_compact_chunk_wire_restores_core_evidence_before_quality_gate():
    chunks,prepared=chunks_and_prepared()
    raw=compact_request(prepared)
    response=LLMResponse(text=json.dumps({'claims':[{'claim_id':'claim-one','text':chunks[0].text,'chunk_id':'c1'}]}),
        metadata=ProviderMetadata(model='fake',mode='fixture_test',prompt_version='test',latency_ms=1))
    provider=SimpleNamespace(generate=Mock(return_value=response),runs=[])
    adapter=CompactTaskProvider(provider,prepared,chunks,3000)
    result=adapter.generate('mcq',raw)
    wire=provider.generate.call_args.args[1]
    assert 'quote' not in json.dumps(wire.user_data)
    assert 'chunk_id' in wire.response_schema['$defs']['Claim']['properties']
    assert 'evidence_ids' not in wire.response_schema['$defs']['Claim']['properties']
    restored=Claim.model_validate(json.loads(result.text)['claims'][0])
    assert restored.evidence_ids == (prepared.evidence[0].reference.evidence_id,)
    assert token_upper_bound(wire.user_data) < token_upper_bound(raw.user_data)
    assert 'evidence_ids' in Claim.model_json_schema()['properties'] # Core schema unchanged.
    critic=raw.model_copy(update={'task':'v2_semantic_review', 'user_data':{'evidence':{'source':chunks[0].text}}})
    assert adapter.wire_request(critic).user_data == critic.user_data # Verifier sees original evidence.


def test_unknown_compact_reference_and_foreign_source_are_rejected():
    chunks,prepared=chunks_and_prepared()
    provider=SimpleNamespace(generate=Mock(return_value=LLMResponse(text=json.dumps({'claims':[
        {'claim_id':'c','text':'private','chunk_id':'other-tenant'}]}),metadata=ProviderMetadata(
            model='fake',mode='fixture_test',prompt_version='test',latency_ms=1))),runs=[])
    adapter=CompactTaskProvider(provider,prepared,chunks,3000)
    with pytest.raises(AICoreError) as error: adapter.generate('mcq',compact_request(prepared))
    assert error.value.error.code=='invalid_compact_reference'
    with pytest.raises(AICoreError): CompactTaskProvider(provider,prepared,(),3000)


def test_pending_blueprint_only_transmits_its_knowledge_and_short_references():
    chunks,prepared=chunks_and_prepared(3)
    adapter=CompactTaskProvider(SimpleNamespace(runs=[]),prepared,chunks,3000)
    original=compact_request(prepared)
    unit=prepared.units[-1].unit
    request=original.model_copy(update={'user_data':{**original.user_data,
        'blueprint':[{'knowledge_unit_id':unit.knowledge_unit_id}]}})
    wire=adapter.wire_request(request)
    assert len(wire.user_data['units'])==1
    assert wire.user_data['units'][0]['knowledge_unit_id']==unit.knowledge_unit_id
    assert len(wire.response_schema['$defs']['Claim']['properties']['chunk_id']['enum'])==1
    # Summary/revision still receive verbatim quotes, without offset/diagnostic duplication.
    summary=adapter.wire_request(original.model_copy(update={'task':'v2_summary'}))
    assert summary.user_data['evidence'][0]['quote']==prepared.evidence[0].reference.quote
    assert 'chunk_start' not in summary.user_data['evidence'][0]
    assert 'content_sha256' not in summary.user_data['units'][0]


def test_v1_prompt_prefers_units_and_drops_duplicate_raw_rag_payload():
    _,prepared=chunks_and_prepared()
    units=[wrapped.unit.model_dump(mode='json') for wrapped in prepared.units]
    request=LLMRequest(task='content_generate:flashcard',system_instruction='Generate',prompt_version='test',response_schema={},
        user_data={'knowledge_units':units,'retrieval_context':{'query':'q','passages':[{'chunk':{'chunk_id':'chunk-0','text':'RAW '*1000}}]},
            'evidence':[w.reference.model_dump(mode='json') for w in prepared.evidence],'existing_artifacts':[]})
    compact=compact_knowledge_request(request,3000)
    assert compact.user_data['knowledge_units'][0]['content']==units[0]['content']
    assert compact.user_data['retrieval_context']['chunk_ids']==['chunk-0']
    assert 'RAW' not in json.dumps(compact.user_data)
    with pytest.raises(AICoreError): compact_knowledge_request(request,128)


def test_routing_fast_tasks_without_changing_deep_generation_or_review():
    settings=Settings(_env_file=None,llm_mode='real_model',openai_api_key='offline',
                      llm_model='base-model',learning_llm_model='deep-model',llm_fast_model='fast-model',review_llm_model='review-model')
    provider=get_llm_provider(settings)
    request=LLMRequest(task='knowledge_extract',system_instruction='extract',user_data={},response_schema={},prompt_version='test')
    with patch('app.services.llm_provider.OpenAIProvider') as transport:
        for task,model in [('knowledge_extract','fast-model'),('topic_suggestions','fast-model'),('quality_semantic_review','review-model'),('content_generate:mcq','deep-model')]:
            provider.generate(request.model_copy(update={'task':task}))
            assert transport.call_args.args[0].model==model
    with patch('app.services.llm_provider.OpenAIProvider') as transport:
        with pytest.raises(AICoreError): provider.generate(request.model_copy(update={'user_data':{'sources':'x'*4000}}))
        transport.assert_not_called()


def test_accepted_cache_short_circuits_provider_and_records_logical_hit(sample,monkeypatch):
    c,engine,settings,alice,bob,doc,_=sample
    payload=body('flashcard');url=f'/api/v1/learning/documents/{doc}/generate'
    first=c.post(url,headers=alice,json=payload)
    assert first.status_code==200,first.text
    with Session(engine) as db:
        row=db.get(LearningArtifact,first.json()['id'])
        # Simulate a persisted accepted gate decision; source lineage is real fixture extraction.
        row.validation_status='accepted';row.quality_json={**row.quality_json,'validation_status':'accepted'}
        db.commit()
    with patch('app.services.learning.get_llm_provider',side_effect=AssertionError('cache did not short circuit')):
        second=c.post(url,headers=alice,json=payload)
        assert second.status_code==200,second.text
        assert second.json()['id']==first.json()['id']
        assert c.post(url,headers=bob,json=payload).status_code==404
    with Session(engine) as db:
        log=db.scalar(select(AIProviderCall).where(AIProviderCall.cache_hit.is_(True)))
        assert log.task_type=='flashcard'
        report=build_report(db,days=7)['usage']
        assert report['totals']['cache_hits']==1
        assert report['totals']['generation_calls']==0
        assert report['by_model']==[] # Cache is not a physical model/cost sample.
    for update in ({'variation_index':1},{'query':'Another specific question'}):
        with patch('app.services.learning.get_llm_provider',side_effect=AssertionError('expected cache miss')):
            assert c.post(url,headers=alice,json={**payload,**update}).status_code==500
    with Session(engine) as db:
        row=db.get(LearningArtifact,first.json()['id'])
        row.validation_status='needs_review';db.commit()
    with patch('app.services.learning.get_llm_provider',side_effect=AssertionError('must not cache unaccepted content')):
        assert c.post(url,headers=alice,json=payload).status_code==500


def test_corrupt_cached_evidence_falls_back_without_serving_accepted_content(sample):
    c,engine,_settings,alice,_bob,doc,_other=sample
    url=f'/api/v1/learning/documents/{doc}/generate';payload=body('flashcard')
    first=c.post(url,headers=alice,json=payload)
    with Session(engine) as db:
        row=db.get(LearningArtifact,first.json()['id'])
        row.validation_status='accepted'
        quality={**row.quality_json,'validation_status':'accepted'}
        quality['source_references']=[{**ref,'quote':'fabricated source'} for ref in quality['source_references']]
        row.quality_json=quality;db.commit()
    with patch('app.services.learning.get_llm_provider',side_effect=AssertionError('cache must miss')):
        assert c.post(url,headers=alice,json=payload).status_code==500


def test_cache_identity_changes_with_revision_hash_model_and_budget(sample):
    _c,engine,settings,_a,_b,doc,_=sample
    with Session(engine) as db:
        document=db.get(Document,doc)
        chunks=tuple(chunk_from_db(row) for row in db.scalars(select(DBChunk).where(DBChunk.document_id==doc)).all())
        request=GenerateLearningRequest(**body('flashcard'))
        original=context_cache_key(document,request,chunks,settings)
        assert context_cache_key(document,request,tuple(reversed(chunks)),settings)==original
        for update in ({'llm_fast_model':'new-extractor'},{'llm_model':'new-generator'},{'max_context_tokens':1000}):
            assert context_cache_key(document,request,chunks,settings.model_copy(update=update))[1]!=original[1]
        document.sha256='c'*64
        assert context_cache_key(document,request,chunks,settings)[1]!=original[1]


def test_production_fixture_guard_runs_before_cache_or_embedding(sample):
    from app.main import app
    from app.core.config import get_settings
    c,_engine,settings,alice,_bob,doc,_other=sample
    app.dependency_overrides[get_settings]=lambda:settings.model_copy(update={'environment':'production'})
    with patch('app.services.learning.get_embedding_service',side_effect=AssertionError('mode guard too late')):
        response=c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json=body('flashcard'))
    assert response.status_code==503
    assert response.json()['detail']=='Fixture LLM cannot run in production'


def test_current_preparation_is_reused_without_extraction(sample):
    _c,engine,settings,_a,_b,doc,_=sample
    settings=settings.model_copy(update={'bge_model_revision':'bge-test'})
    with Session(engine) as db:
        document=db.get(Document,doc)
        chunks=tuple(chunk_from_db(row) for row in db.scalars(select(DBChunk).where(DBChunk.document_id==doc)).all())
        _,prepared=chunks_and_prepared(docid=doc,model=settings.extraction_model,chunks=chunks)
        PostgresPreparationRepository(db,prepared.identity).save(prepared.identity.cache_key,prepared)
        units,refs=prepared_knowledge(db,document,chunks,settings)
        assert len(units)==len(prepared.units) and refs
        assert prepared_knowledge(db,document,chunks,settings.model_copy(update={'llm_fast_model':'changed'})) is None
        state=db.scalar(select(DocumentAIState).where(DocumentAIState.document_id==doc))
        foreign=prepared.identity.model_copy(update={'document_id':'foreign-document'})
        state.preparation_key=foreign.cache_key
        state.preparation_json={**state.preparation_json,'identity':foreign.model_dump(mode='json')}
        db.commit()
        with patch.object(PostgresPreparationRepository,'load',side_effect=AssertionError('cross-document lookup')):
            assert prepared_knowledge(db,document,chunks,settings) is None


@pytest.mark.parametrize('accepted',[True,False])
def test_v2_context_cache_reuses_only_complete_accepted_runs(v2_env,accepted):
    from test_v2_generation_stage3b import sample_output
    from app.services.v2_generation import generate_document
    from app.services.v2_jobs import enqueue, claim_next, finish
    from app.db.models import AIGenerationRunV2
    _c,factory,settings,_alice,_bob,doc,_other=v2_env
    settings=settings.model_copy(update={'ai_v2_generation_enabled':True})
    chunks,prepared=chunks_and_prepared(docid=doc,model=settings.extraction_model,revision=settings.bge_model_revision)
    with factory() as db:
        document=db.get(Document,doc)
        identity=prepared.identity.model_copy(update={'document_hash':document.sha256})
        prepared=PreparationOutput.model_validate({**prepared.model_dump(),'identity':identity})
        for chunk in chunks:
            db.add(DBChunk(id=chunk.chunk_id,document_id=doc,text=chunk.text,page_from=1,page_to=1,
                source_block_ids=list(chunk.source_block_ids),source_spans=[],chunk_index=0,
                pipeline_version=chunk.pipeline_version,parser_version=chunk.parser_version,
                chunker_version=chunk.chunker_version,tokenizer_version=chunk.tokenizer_version,
                content_sha256=chunk.content_sha256,token_count=chunk.token_count))
        db.commit()
        PostgresPreparationRepository(db,identity).save(identity.cache_key,prepared)
        request=request_for(prepared)
        output=sample_output(doc,document.sha256,kind='mcq',accepted=accepted)
        batch=SimpleNamespace(accepted=(output,),provider_runs=(),missing_blueprint_ids=())
        service=SimpleNamespace(generate_mcq_batch=Mock(return_value=batch))
        for number in range(2):
            job,_=enqueue(db,document,owner_id=document.owner_id,kind='learning_generate',
                idempotency_key=f'budget-cache-{number}',allow_external_processing=True,
                generation_request=request.model_dump(mode='json'))
            _,token=claim_next(db,lease_seconds=120)
            with patch('app.services.v2_generation._real_generator',return_value=service):
                result=generate_document(db,document,settings,job_id=job.id,lease_token=token,expected_sha256=document.sha256)
            assert finish(db,job.id,token,result=result)=='completed'
        assert service.generate_mcq_batch.call_count == (1 if accepted else 2)
        runs=db.scalars(select(AIGenerationRunV2)).all()
        assert len(runs)==2
        assert any(run.validation_json.get('cache_hit') for run in runs) is accepted


def test_v1_generation_uses_current_preparation_without_extraction(sample,monkeypatch):
    from app.main import app
    from app.core.config import get_settings
    c,engine,settings,alice,_bob,doc,_other=sample
    settings=settings.model_copy(update={'bge_model_revision':'bge-test'})
    app.dependency_overrides[get_settings]=lambda:settings
    with Session(engine) as db:
        chunks=tuple(chunk_from_db(row) for row in db.scalars(select(DBChunk).where(DBChunk.document_id==doc)).all())
        _,prepared=chunks_and_prepared(docid=doc,model=settings.extraction_model,chunks=chunks)
        PostgresPreparationRepository(db,prepared.identity).save(prepared.identity.cache_key,prepared)
    with patch('app.services.learning.KnowledgeExtractionService.extract',side_effect=AssertionError('extraction repeated')):
        response=c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json=body('flashcard'))
        assert response.status_code==200,response.text
