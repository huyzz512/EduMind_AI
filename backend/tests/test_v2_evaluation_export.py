import json
from pathlib import Path

import pytest
from sqlalchemy import select
from test_v2_generation_stage3b import v2_env, sample_output, set_ready, enable_generation
from app.db.models import AIJobV2, AIGenerationRunV2, Document
from app.services.v2_evaluation_export import export_saved_predictions, source_split
from edumind_ai_core.v2.evaluation import EvaluationManifest, evaluate_manifest


def saved_run(v2_env):
    _client, factory, settings, _alice, _bob, doc_id, _other = v2_env
    with factory() as db:
        state = set_ready(db, doc_id)
        doc = db.get(Document, doc_id)
        job = AIJobV2(owner_id=doc.owner_id, document_id=doc.id, job_type='learning_generate',
            request_hash='c' * 64, status='completed', progress_percent=100,
            request_json={'document_sha256': doc.sha256, 'generation': {'language': 'vi'}})
        db.add(job); db.flush()
        result = sample_output(doc.id, doc.sha256, accepted=False)
        db.add(AIGenerationRunV2(job_id=job.id, state_id=state.id,
            artifact_json={'outputs': [result.model_dump(mode='json')]}, validation_json={}, provider_runs_json=[]))
        db.commit()
        return doc.owner_id, job.id


def test_export_preserves_nonaccepted_outputs_without_inventing_gold_or_latency(v2_env, tmp_path):
    owner, _job = saved_run(v2_env)
    with v2_env[1]() as db:
        metadata = export_saved_predictions(db, owner_id=owner, experiment_id='offline-export',
            output_dir=tmp_path / 'export', source_type='born_digital')
    assert metadata['human_reviews'] == 0
    manifest = EvaluationManifest.model_validate_json((tmp_path / 'export/manifest.json').read_text('utf-8'))
    assert manifest.cases[0].gold_annotation_status == 'draft'
    assert manifest.predictions[0].validation.status == 'needs_review'
    assert manifest.predictions[0].latency_ms is None
    assert manifest.predictions[0].input_tokens is None
    metrics = evaluate_manifest(manifest)
    assert metrics['gold_coverage']['pdfs'] == 0
    assert all(row['unsupported_claim_rate'] is None for row in metrics['methods'].values())
    assert json.loads((tmp_path / 'export/draft_reviews.json').read_text('utf-8'))[0]['scores'] is None
    with v2_env[1]() as db, pytest.raises(FileExistsError):
        export_saved_predictions(db, owner_id=owner, experiment_id='offline-export',
            output_dir=tmp_path / 'export', source_type='born_digital')


def test_export_owner_scope_and_stale_revision_do_not_leak(v2_env, tmp_path):
    owner, jobid = saved_run(v2_env)
    with v2_env[1]() as db:
        with pytest.raises(ValueError, match='No current'):
            export_saved_predictions(db, owner_id='someone-else', experiment_id='scope',
                output_dir=tmp_path / 'denied', source_type='born_digital')
        job = db.get(AIJobV2, jobid)
        db.get(Document, job.document_id).sha256 = 'f' * 64
        db.commit()
        with pytest.raises(ValueError, match='No current'):
            export_saved_predictions(db, owner_id=owner, experiment_id='stale',
                output_dir=tmp_path / 'stale', source_type='born_digital')
    assert not (tmp_path / 'denied').exists() and not (tmp_path / 'stale').exists()


def saved_qa(v2_env,*,legacy=False):
    from hashlib import sha256
    from app.db.models import SourceChunk
    from test_v2_qa import output
    _,factory,_,_,_,docid,_=v2_env
    with factory() as db:
        state=set_ready(db,docid);doc=db.get(Document,docid)
        content='Học có giám sát sử dụng dữ liệu đã được gán nhãn.'
        row=SourceChunk(id='qa-review-chunk',document_id=docid,text=content,page_from=1,page_to=1,
            source_block_ids=['synthetic-block'],source_spans=[],chunk_index=0,
            content_sha256=sha256(content.encode()).hexdigest(),pipeline_version='2.0.0',
            parser_version='synthetic',chunker_version='structure-v1',tokenizer_version='whitespace-v1')
        db.add(row)
        job=AIJobV2(owner_id=doc.owner_id,document_id=docid,job_type='learning_generate',
            request_hash='d'*64,status='completed',progress_percent=100,request_json={
                'document_sha256':doc.sha256,'generation':{'kind':'qa','language':'vi','query':'Học có giám sát dùng dữ liệu nào?'}})
        db.add(job);db.flush()
        generated=output(docid,doc.sha256,abstained=True)
        trace=dict(source_revision=doc.sha256,passages=[],candidates=[dict(chunk_id=row.id,rank=1,rerank_score=.2,fusion_score=.01)],
            trace_version='qa-retrieval-2',candidate_pool_complete=True,source_chunk_hashes={row.id:row.content_sha256},
            algorithm_version='rrf60-diversity-v1',embedding_revision='test-bge',embedding_index_key='b'*64,
            lexical_revision='test-fts',reranker_revision='test-reranker',score_transform='sigmoid',
            top_k=4,token_budget=4000,min_relevance=.5)
        run=AIGenerationRunV2(job_id=job.id,state_id=state.id,
            artifact_json={'outputs':[generated.model_dump(mode='json')]},
            validation_json={'retrieval':{} if legacy else trace},provider_runs_json=[])
        db.add(run);db.commit()
        return doc.owner_id,job.id


@pytest.mark.parametrize('legacy',[False,True])
def test_qa_packet_contains_question_and_sources_but_no_invented_labels(v2_env,tmp_path,legacy):
    from edumind_ai_core.v2.qa_evaluation import QAReviewBundle,review_status
    owner,jobid=saved_qa(v2_env,legacy=legacy)
    with v2_env[1]() as db:
        metadata=export_saved_predictions(db,owner_id=owner,experiment_id='qa-review-test',
            output_dir=tmp_path/'qa',source_type='born_digital')
    packet=QAReviewBundle.model_validate_json((tmp_path/'qa/qa_review_bundle.json').read_text('utf-8'))
    assert len(packet.cases)==1 and packet.cases[0].question=='Học có giám sát dùng dữ liệu nào?'
    assert packet.cases[0].source_chunks[0].text.startswith('Học có giám sát')
    assert (packet.cases[0].retrieval is None)==legacy
    assert review_status(packet)['gold_answer_accuracy'] is None
    assert metadata['qa_calibration_eligible']==int(not legacy)
    assert metadata['human_reviews']==0
    assert 'Chấm QA tiếng Việt' in (tmp_path/'qa/qa_review.html').read_text('utf-8')


@pytest.mark.parametrize('fault',['source_changed','foreign_candidate','foreign_state'])
def test_qa_review_rejects_corrupt_or_cross_document_context(v2_env,tmp_path,fault):
    from hashlib import sha256
    from app.db.models import SourceChunk
    owner,jobid=saved_qa(v2_env)
    with v2_env[1]() as db:
        run=db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id==jobid))
        if fault=='source_changed':
            chunk=db.get(SourceChunk,'qa-review-chunk');chunk.text='Nội dung nguồn đã thay đổi.'
            chunk.content_sha256=sha256(chunk.text.encode()).hexdigest()
        elif fault=='foreign_candidate':
            trace={**run.validation_json['retrieval'],'candidates':[dict(chunk_id='foreign-source',rank=1,rerank_score=.9,fusion_score=.01)]}
            run.validation_json={'retrieval':trace}
        else:
            run.state_id=set_ready(db,v2_env[6]).id
        db.commit()
        metadata=export_saved_predictions(db,owner_id=owner,experiment_id='qa-review-test',
            output_dir=tmp_path/'invalid',source_type='born_digital')
    assert metadata['qa_review_cases']==0 and metadata['skipped']['qa_context_unavailable']==1
    packet=json.loads((tmp_path/'invalid/qa_review_bundle.json').read_text('utf-8'))
    assert packet['cases']==[]
