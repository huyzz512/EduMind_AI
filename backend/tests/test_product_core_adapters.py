"""Application adapters must preserve Core IDs, source scope and human-label semantics."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from test_learning import sample
from test_data_centric import artifact_target, proposal
from test_v2_generation_stage3b import v2_env
from test_v2_ui_quiz_stage4 import build_mcq
from app.db.models import ContentReview, Document, LearningArtifact, User
from app.db.models.quiz import LearnerMastery
from app.services.concept_identity import normalize_concept_id, normalize_concept_ids
from app.services.content_review import to_human_evaluation_record
from app.services.learning import record_bkt_observation, lock_mastery_concepts
from app.services.v2_qa_review_export import ContentReviewBinding, export_content_reviews
from edumind_ai_core.v2.qa_evaluation import fingerprint
from edumind_ai_core.contracts.content import LearningContentCandidate


def test_concept_identity_preserves_ids_primary_order_and_rejects_ambiguous_names():
    assert normalize_concept_ids((' C-ID ', 'other', 'C-ID')) == ('C-ID', 'other')
    assert normalize_concept_ids(('C-ID', 'c-id')) == ('C-ID', 'c-id')
    registry = (('C-ID', 'Học máy'), ('other', 'Mạng'))
    assert normalize_concept_id(' HỌC   MÁY ', concepts=registry) == 'C-ID'
    assert normalize_concept_id('C-ID', concepts=registry) == 'C-ID'
    for value, entries in [('unknown', registry), ('học máy', (*registry, ('duplicate', 'Học máy')))]:
        with pytest.raises(ValueError):
            normalize_concept_id(value, concepts=entries)
    with pytest.raises(ValueError):
        normalize_concept_ids(())


def test_verified_correction_is_not_inferred_correctness_or_annotation_authorship():
    row = SimpleNamespace(status='verified', reviewer_id='moderator', reporter_id='reporter',
        reviewed_at=datetime.now(timezone.utc))
    args = dict(artifact_id='artifact', gold_record_id='gold', prediction_sha256='a'*64,
        rubric_version='human-v1', concept_ids=('C-ID',))
    draft = to_human_evaluation_record(row, **args)
    assert draft.annotation_status == 'draft' and draft.correctness == draft.grounding == 'uncertain'
    assert draft.annotator_ref is None and draft.reviewed_at is None
    with pytest.raises(ValueError):
        to_human_evaluation_record(row, **args, annotation_status='human_reviewed')
    record = to_human_evaluation_record(row, **args, correctness='incorrect', grounding='unsupported',
        annotation_status='human_reviewed', annotator_ref='human-author', annotation_reviewed_at=row.reviewed_at)
    assert record.correctness == 'incorrect' and record.annotator_ref == 'human-author'
    with pytest.raises(ValidationError):
        ContentReviewBinding(review_id='review', gold_record_id='gold', rubric_version='v1',
            annotation_status='human_reviewed', annotator_ref='author', reviewed_at=row.reviewed_at)
    row.reviewer_id = row.reporter_id
    with pytest.raises(ValueError):
        to_human_evaluation_record(row, **args, annotation_status='human_reviewed',
            annotator_ref='human-author', annotation_reviewed_at=row.reviewed_at)


def test_content_review_export_is_owner_revision_scoped_and_fingerprints_actual_candidate(sample):
    client, engine, alice, bob, doc_id, other, aid = artifact_target(sample)
    body = proposal(client, alice, doc_id, aid)
    response = client.post(f'/api/v1/learning/documents/{doc_id}/reviews', headers=alice, json=body)
    rid = response.json()['history'][0]['id']
    binding = dict(review_id=rid, gold_record_id='explicit-gold', rubric_version='human-v1')
    with Session(engine) as db:
        doc = db.get(Document, doc_id)
        candidate = LearningContentCandidate.model_validate(db.get(LearningArtifact, aid).candidate_json)
        result, = export_content_reviews(db, owner_id=doc.owner_id, document_ids=[doc_id], bindings=[binding])
        assert result.artifact_id == candidate.artifact_id and result.prediction_sha256 == fingerprint(candidate)
        assert result.annotation_status == 'draft' and result.correctness == 'uncertain'
        for owner, scope, bindings in [('foreign-owner', [doc_id], [binding]),
                (doc.owner_id, [other], [binding]), (doc.owner_id, [doc_id], [binding, binding])]:
            with pytest.raises(ValueError):
                export_content_reviews(db, owner_id=owner, document_ids=scope, bindings=bindings)
        row = db.get(ContentReview, rid)
        moderator = db.scalar(select(User).where(User.email == 'bob@unit.test'))
        row.status, row.reviewer_id, row.reviewed_at = 'verified', moderator.id, datetime.now(timezone.utc)
        with pytest.raises(ValueError, match='real-model'):
            export_content_reviews(db, owner_id=doc.owner_id, document_ids=[doc_id], bindings=[{
                **binding, 'annotation_status': 'human_reviewed', 'correctness': 'incorrect',
                'grounding': 'unsupported', 'annotator_ref': 'author', 'reviewed_at': row.reviewed_at}])
        doc.sha256 = 'f'*64
        with pytest.raises(ValueError, match='stale'):
            export_content_reviews(db, owner_id=doc.owner_id, document_ids=[doc_id], bindings=[binding])


def test_v1_and_v2_observations_converge_on_authoritative_concept_without_changing_engine(v2_env):
    client, factory, alice, _bob, doc_id, job_id = build_mcq(v2_env)
    with factory() as db:
        learner = db.get(Document, doc_id).owner_id
        lock_mastery_concepts(db, learner, ())  # Empty submissions have no lock work.
        lock_mastery_concepts(db, learner, (' concept-class ',))
        record_bkt_observation(db, learner_id=learner, question_id='v1-question',
            concept_ids=(' concept-class ',), observation_id='v1-observation', is_correct=True)
        db.commit()
        before = db.scalar(select(LearnerMastery)).mastery
    result = client.post(f'/api/v1/pipeline-v2/jobs/{job_id}/quiz/submit', headers=alice,
        json={'answers': [{'item_id': 'q1', 'selected_option_id': 'a'}]})
    assert result.status_code == 200, result.text
    with factory() as db:
        rows = db.scalars(select(LearnerMastery)).all()
        assert len(rows) == 1 and rows[0].concept_id == 'concept-class' and rows[0].mastery > before
