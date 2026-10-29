"""Safe v2 preview MCQ grading: private until submit, idempotent, owner-scoped."""
from hashlib import sha256
from sqlalchemy import select
from test_v2_generation_stage3b import v2_env, sample_output, set_ready, enable_generation
from app.db.models import AIJobV2, AIGenerationRunV2, AIQuizSubmissionV2, Document


def build_mcq(v2_env):
    c, factory, settings, alice, bob, doc, other = v2_env
    enable_generation(settings)
    with factory() as db:
        state = set_ready(db, doc)
        document = db.get(Document, doc)
        job = AIJobV2(owner_id=document.owner_id, document_id=doc,
            request_hash=sha256(b'stage4-mcq').hexdigest(), job_type='learning_generate',
            status='completed', progress_percent=100, request_json={'document_sha256':document.sha256})
        db.add(job)
        db.flush()
        output = sample_output(doc, document.sha256, kind='mcq')
        db.add(AIGenerationRunV2(job_id=job.id, state_id=state.id,
            artifact_json={'outputs':[output.model_dump(mode='json')]},
            validation_json={'statuses':['accepted']}, provider_runs_json=[]))
        jobid = job.id
        db.commit()
    return c, factory, alice, bob, doc, jobid


def test_v2_quiz_pre_submit_no_keys_and_owner_acl(v2_env):
    c, factory, alice, bob, doc, jobid = build_mcq(v2_env)
    base=f'/api/v1/pipeline-v2/jobs/{jobid}'
    a=c.get(base+'/artifacts',headers=alice)
    assert a.status_code == 200 and a.json()['accepted'] == 1
    assert 'correct_option_id' not in a.text and 'explanation' not in a.text
    assert c.get(base+'/quiz/result',headers=alice).status_code == 404
    assert c.get(base+'/quiz/result',headers=bob).status_code == 404
    assert c.post(base+'/quiz/submit',headers=bob,json={'answers':[{'item_id':'q1','selected_option_id':'a'}]}).status_code == 404
    with factory() as db:
        assert not db.scalars(select(AIQuizSubmissionV2)).all()


def test_v2_quiz_submission_once_and_validation(v2_env):
    c, factory, alice, bob, doc, jobid = build_mcq(v2_env)
    base=f'/api/v1/pipeline-v2/jobs/{jobid}/quiz'
    assert c.post(base+'/submit',headers=alice,json={'answers':[]}).status_code == 422
    assert c.post(base+'/submit',headers=alice,json={'answers':[{'item_id':'q1','selected_option_id':'z'}]}).status_code == 422
    assert c.post(base+'/submit',headers=alice,json={'answers':[{'item_id':'q1','selected_option_id':'a'}], 'correct_option_id':'a'}).status_code == 422
    answers={'answers':[{'item_id':'q1','selected_option_id':'b'}]}
    response=c.post(base+'/submit',headers=alice,json=answers)
    assert response.status_code == 200,response.text
    assert response.json()['score_percent'] == 0
    assert response.json()['answers'][0]['correct_option_id'] == 'a'
    assert response.json()['bkt_updated'] is False
    assert c.post(base+'/submit',headers=alice,json=answers).json() == response.json()
    assert c.post(base+'/submit',headers=alice,json={'answers':[{'item_id':'q1','selected_option_id':'a'}]}).status_code == 409
    assert c.get(base+'/result',headers=alice).json() == response.json()
    with factory() as db:
        assert len(db.scalars(select(AIQuizSubmissionV2)).all()) == 1


def test_v2_quiz_hash_change_blocks_grading(v2_env):
    c, factory, alice, bob, doc, jobid = build_mcq(v2_env)
    with factory() as db:
        db.get(Document,doc).sha256='f'*64
        db.commit()
    response=c.post(f'/api/v1/pipeline-v2/jobs/{jobid}/quiz/submit',headers=alice,
         json={'answers':[{'item_id':'q1','selected_option_id':'a'}]})
    assert response.status_code==409
    with factory() as db:
        assert not db.scalars(select(AIQuizSubmissionV2)).all()


def test_needs_review_quiz_cannot_be_graded(v2_env):
    c, factory, settings, alice, bob, doc, other = v2_env
    enable_generation(settings)
    with factory() as db:
        state = set_ready(db, doc)
        d = db.get(Document, doc)
        job = AIJobV2(owner_id=d.owner_id, document_id=doc,
            request_hash=sha256(b'unaccepted-quiz').hexdigest(),
            job_type='learning_generate',status='completed',progress_percent=100,
            request_json={'document_sha256':d.sha256})
        db.add(job);db.flush()
        unaccepted = sample_output(doc,d.sha256,kind='mcq',accepted=False)
        db.add(AIGenerationRunV2(job_id=job.id,state_id=state.id,
            artifact_json={'outputs':[unaccepted.model_dump(mode='json')]},
            validation_json={'statuses':['needs_review']},provider_runs_json=[]))
        jobid=job.id;db.commit()
    assert c.get(f'/api/v1/pipeline-v2/jobs/{jobid}/artifacts',headers=alice).json()['artifacts']==[]
    r=c.post(f'/api/v1/pipeline-v2/jobs/{jobid}/quiz/submit',headers=alice,
        json={'answers':[{'item_id':'q1','selected_option_id':'a'}]})
    assert r.status_code==409
    with factory() as db:
        assert not db.scalars(select(AIQuizSubmissionV2)).all()
