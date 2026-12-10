"""Data-Centric observations and human feedback, no LLM calls or real user data."""
from copy import deepcopy
from unittest.mock import patch
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_learning import sample, body
from app.db.models import (ContentReview, Document, DocumentPage, LearningArtifact, User,
    SourceChunk, ChunkEmbedding, QuizSession, QuizItem, LearnerMastery)
from app.services.document_quality import page_observation


def artifact_target(sample):
    c,engine,_settings,alice,bob,doc,other=sample
    result=c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json=body('flashcard'))
    assert result.status_code==200,result.text
    with Session(engine) as db:
        row=db.get(LearningArtifact,result.json()['id'])
        row.validation_status='accepted'
        row.quality_json={**row.quality_json,'validation_status':'accepted'}
        db.commit();aid=row.id
    return c,engine,alice,bob,doc,other,aid


def proposal(c,headers,doc,artifact,key='review-request-00001'):
    query={'target_type':'artifact','target_id':artifact}
    history=c.get(f'/api/v1/learning/documents/{doc}/reviews',headers=headers,params=query)
    assert history.status_code==200,history.text
    return {**query,'expected_revision':history.json()['target_revision'],'client_request_id':key,
        'reason':'knowledge_error','suggestion':'Cần đối chiếu lại khái niệm với nguồn ở trang 1.'}


def admin_headers(engine,headers):
    with Session(engine) as db:
        user=db.scalar(select(User).where(User.email=='bob@unit.test'));user.role='admin';db.commit()
    return headers


def test_page_observations_keep_unknown_confidence_and_report_real_characters():
    page=DocumentPage(page_number=1,raw_text='Văn bản ▯ \ue123 �',cleaned_text='Văn bản',needs_ocr=False,
                      diagnostics={'warnings':['formula_unverified'],'extraction_confidence':float('nan')})
    result=page_observation(page)
    assert result['broken_character_count']==3
    assert result['extraction_confidence'] is None
    assert 0<result['character_integrity']<1
    assert 'broken_font_characters' in result['warnings'] and 'formula_unverified' in result['warnings']
    empty=page_observation(DocumentPage(page_number=2,raw_text='',needs_ocr=True,diagnostics={}))
    assert empty['character_integrity'] is None and empty['extraction_confidence'] is None
    assert 'needs_ocr' in empty['warnings'] and 'no_extracted_text' in empty['warnings']


def test_quality_report_enforces_owner_and_does_not_invent_vector_or_gate_completion(sample):
    c,engine,_settings,alice,bob,doc,_=sample
    with Session(engine) as db:
        db.get(Document,doc).page_count=2
        db.add_all([DocumentPage(document_id=doc,page_number=1,raw_text='Nội dung sạch.',cleaned_text='Nội dung sạch.',needs_ocr=False,diagnostics={}),
            DocumentPage(document_id=doc,page_number=2,raw_text='▯T: Công thức',cleaned_text='Công thức',needs_ocr=False,diagnostics={'warnings':['formula_unverified']})])
        db.commit()
    url=f'/api/v1/documents/{doc}/quality'
    assert c.get(url,headers=bob).status_code==404
    assert c.get(url).status_code==401
    result=c.get(url,headers=alice)
    assert result.status_code==200,result.text
    data=result.json()
    assert data['chunk_count']==data['valid_chunks']==3 and data['invalid_chunks']==0
    states={step['id']:step['state'] for step in data['stages']}
    assert states=={'read':'done','clean':'done','chunk':'done','embed':'pending','quality':'pending'}
    assert data['quality']['accepted']==0 and data['embedded_chunks']==0
    assert data['pages'][0]['extraction_confidence'] is None
    assert data['warning_counts']['broken_font_characters']==1
    with Session(engine) as db:
        page=db.scalar(select(DocumentPage).where(DocumentPage.document_id==doc,DocumentPage.page_number==2))
        page.needs_ocr=True;db.commit()
    partial=c.get(url,headers=alice).json()
    assert next(step['state'] for step in partial['stages'] if step['id']=='read')=='partial'


def test_embedding_report_does_not_merge_partial_model_revisions(sample):
    c,engine,_settings,alice,_bob,doc,_=sample
    with Session(engine) as db:
        ids=db.scalars(select(SourceChunk.id).where(SourceChunk.document_id==doc)).all()
        for index,cid in enumerate(ids):
            db.add(ChunkEmbedding(chunk_id=cid,index_key='index-a' if index<2 else 'index-b',metadata_json={},embedding=[0]*1024))
        db.commit()
    data=c.get(f'/api/v1/documents/{doc}/quality',headers=alice).json()
    assert data['embedded_chunks']==2
    assert next(step['state'] for step in data['stages'] if step['id']=='embed')=='partial'


def test_quality_gate_timeline_ignores_stale_or_unbound_artifact_revisions(sample):
    c,engine,_settings,alice,_bob,doc,_=sample
    with Session(engine) as db:
        for index,quality in enumerate(({'source_revision_sha256':'c'*64},{})):
            db.add(LearningArtifact(document_id=doc,candidate_id=f'old-quality-{index}',artifact_type='flashcard',
                mode='real_model',validation_status='accepted',topic='History',query='History',
                candidate_json={},quality_json=quality))
        db.commit()
    report=c.get(f'/api/v1/documents/{doc}/quality',headers=alice).json()
    assert report['quality']['accepted']==0
    assert next(step['state'] for step in report['stages'] if step['id']=='quality')=='pending'


def test_reporting_is_pending_idempotent_owner_scoped_and_never_auto_verifies(sample):
    c,engine,alice,bob,doc,_other,aid=artifact_target(sample)
    payload=proposal(c,alice,doc,aid)
    url=f'/api/v1/learning/documents/{doc}/reviews'
    with patch('app.services.llm_provider.get_llm_provider',side_effect=AssertionError('feedback must not call AI')):
        assert c.post(url,headers=bob,json=payload).status_code==404
        assert c.post(url,headers=alice,json={**payload,'status':'verified'}).status_code==422
        response=c.post(url,headers=alice,json=payload)
        assert response.status_code==201,response.text
        assert response.json()['version']=='1.0' and response.json()['verification']=='ai_generated'
        assert response.json()['history'][0]['status']=='pending'
        assert c.post(url,headers=alice,json=payload).json()==response.json()
    with Session(engine) as db:
        assert len(db.scalars(select(ContentReview)).all())==1
        assert not db.scalars(select(LearnerMastery)).all()
    assert c.post(url,headers=alice,json={**payload,'suggestion':'Nội dung khác với cùng một mã gửi.'}).status_code==409
    assert c.get(url,headers=bob,params={'target_type':'artifact','target_id':aid}).status_code==404


def test_verified_notes_require_separate_admin_and_preserve_quiz_gate_and_bkt(sample):
    c,engine,alice,bob,doc,_other,aid=artifact_target(sample)
    payload=proposal(c,alice,doc,aid)
    history=c.post(f'/api/v1/learning/documents/{doc}/reviews',headers=alice,json=payload).json()
    rid=history['history'][0]['id']
    decision={'decision':'verified','note':'Đã đối chiếu dẫn chứng: cần bổ sung cách diễn giải này.','expected_revision':payload['expected_revision']}
    endpoint=f'/api/v1/admin/content-reviews/{rid}/decision'
    assert c.post(endpoint,headers=alice,json=decision).status_code==403
    with Session(engine) as db:
        row=db.get(LearningArtifact,aid);original=(deepcopy(row.candidate_json),deepcopy(row.quality_json),row.validation_status)
        user=db.scalar(select(User).where(User.email=='alice@unit.test'));user.role='admin';db.commit()
    assert c.post(endpoint,headers=alice,json=decision).status_code==403 # No self-verification.
    admin=admin_headers(engine,bob)
    context=c.get(f'/api/v1/admin/content-reviews/{rid}',headers=admin)
    assert context.status_code==200 and context.json()['sources']
    response=c.post(endpoint,headers=admin,json=decision)
    assert response.status_code==200,response.text
    assert response.json()['published_version']==1
    assert c.post(endpoint,headers=admin,json=decision).json()==response.json()
    assert c.post(endpoint,headers=admin,json={**decision,'note':'Không được ghi đè ghi chú đã xuất bản.'}).status_code==409
    fresh=c.get(f'/api/v1/learning/documents/{doc}/reviews',headers=alice,params={'target_type':'artifact','target_id':aid}).json()
    assert fresh['version']=='1.1' and fresh['verification']=='verified_note'
    with Session(engine) as db:
        row=db.get(LearningArtifact,aid)
        assert (row.candidate_json,row.quality_json,row.validation_status)==original
        assert not db.scalars(select(LearnerMastery)).all()


def test_stale_source_and_missing_evidence_cannot_publish_verified_note(sample):
    c,engine,alice,bob,doc,_other,aid=artifact_target(sample)
    payload=proposal(c,alice,doc,aid)
    history=c.post(f'/api/v1/learning/documents/{doc}/reviews',headers=alice,json=payload).json()
    rid=history['history'][0]['id'];admin=admin_headers(engine,bob)
    endpoint=f'/api/v1/admin/content-reviews/{rid}/decision'
    decision={'decision':'verified','note':'Đề xuất cần được kiểm tra lại.','expected_revision':payload['expected_revision']}
    with Session(engine) as db:
        artifact=db.get(LearningArtifact,aid);artifact.quality_json={**artifact.quality_json,'source_references':[]};db.commit()
    assert c.post(endpoint,headers=admin,json=decision).status_code==409
    with Session(engine) as db: db.get(Document,doc).sha256='c'*64;db.commit()
    assert c.post(endpoint,headers=admin,json=decision).status_code==409
    assert c.post(f'/api/v1/learning/documents/{doc}/reviews',headers=alice,json=payload).status_code==409


def test_quiz_item_feedback_resolves_private_source_without_exposing_answer_keys(sample):
    c,engine,alice,bob,doc,_other,_aid=artifact_target(sample)
    c.post(f'/api/v1/learning/documents/{doc}/generate',headers=alice,json=body('mcq'))
    with Session(engine) as db:
        artifact=db.scalar(select(LearningArtifact).where(LearningArtifact.artifact_type=='mcq'))
        owner=db.get(Document,doc).owner_id
        session=QuizSession(document_id=doc,owner_id=owner,status='in_progress',total_questions=1,selection_json={})
        db.add(session);db.flush()
        item=QuizItem(session_id=session.id,source_artifact_id=artifact.id,question_id='question',primary_concept_id='concept',
            position=1,question_json=artifact.candidate_json['payload'])
        db.add(item);db.commit();item_id=item.id
    url=f'/api/v1/learning/documents/{doc}/reviews'
    response=c.get(url,headers=alice,params={'target_type':'quiz_item','target_id':item_id})
    assert response.status_code==200,response.text
    assert 'correct_option_id' not in response.text and 'explanation' not in response.text
    assert c.get(url,headers=bob,params={'target_type':'quiz_item','target_id':item_id}).status_code==404
