"""Step 9: isolated SQLite tests, never use backend/.env or real PostgreSQL."""
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Document, LearningArtifact, User
from app.db.models.quiz import QuizAnswer, LearnerMastery, QuizSession
from app.db.session import get_db
from app.main import app


def artifact(doc, question_id, accepted=True, concept="routing", name="Route"):
    return LearningArtifact(document_id=doc, candidate_id=f"candidate-{question_id}",
        artifact_type="mcq", mode="fixture_test", validation_status="accepted" if accepted else "needs_review",
        topic="Internet", query="router", candidate_json={"payload":{
            "kind":"mcq", "question_id":question_id, "question_text": f"What is {name}?",
            "options":[{"option_id":"A", "text":"Network concept"}, {"option_id":"B", "text":"Incorrect"}],
            "correct_option_id":"A", "explanation":"Evidence from source", "concept_ids":[concept],
            "difficulty":"easy", "evidence_ids":["evid-1"]}}, quality_json={"validation_status": "accepted" if accepted else "needs_review"})

@pytest.fixture
def ctx():
    engine = create_engine("sqlite+pysqlite:///:memory:",connect_args={"check_same_thread":False},poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def fk(connection, _): connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    settings=Settings(_env_file=None,environment="test",jwt_secret_key="unit-test-secret-12345678901234567890",database_url="sqlite+pysqlite:///:memory:")
    with Session(engine) as db:
        alice=User(email="alice@test.com",full_name="Alice",password_hash=hash_password("Password123!"))
        bob=User(email="bob@test.com",full_name="Bob",password_hash=hash_password("Password123!"))
        db.add_all([alice,bob]);db.flush()
        document=Document(owner_id=alice.id,original_filename="router.pdf",status="processed",storage_ref="fixture:router",sha256="a"*64)
        db.add(document);db.flush()
        db.add_all([
            artifact(document.id,"question-1"),
            artifact(document.id,"question-2",concept="switch",name="Switch"),
            # Same question/answer/concept under another model-provided ID must not
            # increase the usable bank size.
            artifact(document.id,"question-duplicate"),
            artifact(document.id,"review",accepted=False),
        ])
        aid,bid,docid=alice.id,bob.id,document.id
        db.commit()
    def override_db():
        with Session(engine) as session: yield session
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[get_settings]=lambda:settings
    try:
        with TestClient(app) as c:
            yield c, engine, docid, {"Authorization":"Bearer "+create_access_token(aid,settings)}, {"Authorization":"Bearer "+create_access_token(bid,settings)}
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

def start(c,doc,headers,count=3):
    return c.post(f"/api/v1/quiz/documents/{doc}/sessions",headers=headers,json={"requested_count":count,"seed":42})

def test_start_has_no_answer_key_and_only_accepted(ctx):
    c,engine,doc,alice,_=ctx
    result=start(c,doc,alice)
    assert result.status_code==201,result.text
    data=result.json()
    assert data['total_questions']==2
    assert data['selection_status']=='insufficient_pool'
    assert len(data['questions'])==2
    assert 'correct_option_id' not in result.text and 'explanation' not in result.text
    with Session(engine) as db:
        assert db.query(QuizSession).count()==1

def test_auth_and_ownership(ctx):
    c,_,doc,alice,bob=ctx
    assert start(c,doc,{}).status_code==401
    assert start(c,doc,bob).status_code==404
    own=start(c,doc,alice).json()['id']
    assert c.get(f"/api/v1/quiz/sessions/{own}",headers=bob).status_code==404
    assert c.post(f"/api/v1/quiz/sessions/{own}/submit",headers=bob,json={'answers':[{'item_id':'x','selected_option_id':'A'}]}).status_code==404
    assert c.get(f"/api/v1/quiz/sessions/{own}/result",headers=alice).status_code==409


def test_product_concept_filter_narrows_pool_before_unchanged_recommendation(ctx):
    c, engine, doc, alice, _ = ctx
    with Session(engine) as db:
        first = db.scalar(select(LearningArtifact).where(LearningArtifact.candidate_id == "candidate-question-1"))
        first.candidate_json = {**first.candidate_json, "payload": {**first.candidate_json["payload"], "concept_ids": ["routing", "switch"]}}
        db.commit()
    path = f"/api/v1/quiz/documents/{doc}"
    payload = {"requested_count": 5, "seed": 42, "concept_id": "switch", "topic": "Selected node label"}
    recommendation = c.post(path + "/recommendations", headers=alice, json=payload)
    assert recommendation.status_code == 200
    assert recommendation.json()["selected_question_ids"] == ["question-2"]
    session = c.post(path + "/sessions", headers=alice, json=payload)
    assert session.status_code == 201
    assert [q["question_id"] for q in session.json()["questions"]] == ["question-2"]
    assert "source_artifact_id" not in session.text
    no_pool = c.post(path + "/recommendations", headers=alice, json={**payload, "concept_id": "not-in-pdf"})
    assert no_pool.json()["selected_question_ids"] == []


def test_priority_targets_are_owner_scoped_actionable_and_sorted_by_existing_bkt(ctx):
    c, _, doc, alice, bob = ctx
    session = start(c, doc, alice, count=2).json()
    answers = [{"item_id": question["item_id"], "selected_option_id": "B" if question["question_id"] == "question-1" else "A"} for question in session["questions"]]
    graded = c.post(f"/api/v1/quiz/sessions/{session['id']}/submit", headers=alice, json={"answers": answers})
    assert graded.status_code == 200
    assert all(answer["source_artifact_id"] for answer in graded.json()["answers"])
    targets = c.get("/api/v1/quiz/me/review-targets", headers=alice)
    assert targets.status_code == 200
    rows = targets.json()
    assert len(rows) == 2
    assert rows[0]["mastery"] <= rows[1]["mastery"]
    assert {row["document_id"] for row in rows} == {doc}
    assert "correct_option_id" not in targets.text
    assert c.get("/api/v1/quiz/me/review-targets", headers=bob).json() == []
    assert c.get("/api/v1/quiz/me/review-targets").status_code == 401

def test_grading_updates_bkt_once_and_retry_idempotent(ctx):
    c,engine,doc,alice,_=ctx
    data=start(c,doc,alice,count=2).json()
    questions=data['questions'];answers=[{'item_id':q['item_id'],'selected_option_id':'A'} for q in questions]
    payload={'answers':answers}
    end=c.post(f"/api/v1/quiz/sessions/{data['id']}/submit",headers=alice,json=payload)
    assert end.status_code==200,end.text
    assert end.json()['score_percent']==100 and end.json()['correct_count']==2
    assert all(a['mastery_next']>0 for a in end.json()['answers'])
    again=c.post(f"/api/v1/quiz/sessions/{data['id']}/submit",headers=alice,json={'answers':list(reversed(answers))})
    assert again.status_code==200 and again.json()==end.json()
    with Session(engine) as db:
        assert db.query(QuizAnswer).count()==2
        assert db.query(LearnerMastery).count()==2
    result=c.get(f"/api/v1/quiz/sessions/{data['id']}/result",headers=alice)
    assert result.json()==end.json()
    master=c.get("/api/v1/quiz/me/mastery",headers=alice).json()
    assert len(master)==2 and all(x['parameter_version']=='assumed-v1' for x in master)
    assert len(c.get('/api/v1/quiz/me/history',headers=alice).json())==1

def test_invalid_submission_atomic(ctx):
    c,engine,doc,alice,_=ctx
    session=start(c,doc,alice,count=2).json()
    questions=session['questions']
    path=f"/api/v1/quiz/sessions/{session['id']}/submit"
    assert c.post(path,headers=alice,json={'answers':[{'item_id':questions[0]['item_id'],'selected_option_id':'A'}]}).status_code==422
    assert c.post(path,headers=alice,json={'answers':[
        {'item_id':questions[0]['item_id'],'selected_option_id':'A'},
        {'item_id':questions[1]['item_id'],'selected_option_id':'bogus'}]}).status_code==422
    assert c.post(path,headers=alice,json={'answers':[
        {'item_id':questions[0]['item_id'],'selected_option_id':'A'},
        {'item_id':questions[0]['item_id'],'selected_option_id':'A'}]}).status_code==422
    with Session(engine) as db:
        assert db.query(QuizAnswer).count()==0 and db.query(LearnerMastery).count()==0
    good={'answers':[{'item_id':q['item_id'],'selected_option_id':'A'} for q in questions]}
    assert c.post(path,headers=alice,json=good).status_code==200
    good['answers'][0]['selected_option_id']='B'
    assert c.post(path,headers=alice,json=good).status_code==409
    with Session(engine) as db: assert db.query(QuizAnswer).count()==2

def test_recommendation_and_cold_start(ctx):
    c,_,doc,alice,bob=ctx
    req={'requested_count':5,'seed':11}
    r=c.post(f'/api/v1/quiz/documents/{doc}/recommendations',headers=alice,json=req)
    assert r.status_code==200,r.text
    assert len(r.json()['selected_question_ids'])==2
    assert r.json()['status']=='insufficient_pool'
    assert any('cold_start_assumption' in x for x in r.json()['fallback_reasons'])
    assert c.post(f'/api/v1/quiz/documents/{doc}/recommendations',headers=bob,json=req).status_code==404

def test_mcq_generator_contract_is_available():
    from app.schemas.learning import GenerateLearningRequest
    from app.services.learning import GENERATOR_BY_TYPE
    assert GenerateLearningRequest(artifact_type='mcq',topic='Network',query='Routing').artifact_type=='mcq'
    assert 'mcq' in GENERATOR_BY_TYPE

def test_mcq_learning_api_never_reveals_correct_answer(ctx):
    c,_,doc,alice,_=ctx
    r=c.get(f'/api/v1/learning/documents/{doc}/artifacts',headers=alice)
    assert r.status_code==200
    accepted=[x for x in r.json() if x['artifact_type']=='mcq' and x['status']=='accepted']
    # The artifact audit API preserves all accepted generation records. The
    # quiz bank separately collapses equivalent content (covered above).
    assert len(accepted)==3
    assert all(x['payload'] is None for x in accepted)
    assert 'correct_option_id' not in r.text

def test_no_eligible_pool_returns_409(ctx):
    c,engine,doc,alice,_=ctx
    with Session(engine) as db:
        for a in db.query(LearningArtifact).filter(LearningArtifact.document_id==doc):
            a.validation_status='needs_review'
        db.commit()
    assert start(c,doc,alice).status_code==409
