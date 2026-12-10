"""Quiz orchestration belongs to Dai; Bayesian math and selection belong to Huy."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import unicodedata
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from edumind_ai_core.bkt.engine import BKTService, classify_mastery
from edumind_ai_core.contracts.content import MCQContent
from edumind_ai_core.contracts.learning import (
    BKTObservation, BKTParameters, RecommendationQuestion, RecommendationRequest,
)
from edumind_ai_core.recommendation.service import RecommendationService
from app.db.models import Document, LearningArtifact
from app.db.models.quiz import QuizAnswer, QuizItem, QuizSession, LearnerMastery
from app.schemas.quiz import (CreateQuizRequest, SubmitQuizRequest, QuizSessionResponse,
    PublicQuestion, PublicOption, QuizResultResponse, GradedAnswer, QuizHistoryItem,
    MasteryResponse, RecommendationResponse, ReviewTarget)

BKT_PARAMS = BKTParameters()  # Assumed defaults; NOT fitted from real learners.


def _normalized_mcq_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def mcq_fingerprint(content: MCQContent) -> str:
    """Content identity independent of model-provided candidate/question IDs."""
    correct = next(option.text for option in content.options
                   if option.option_id == content.correct_option_id)
    identity = {
        "question": _normalized_mcq_text(content.question_text),
        "correct_answer": _normalized_mcq_text(correct),
        "concept_ids": sorted(content.concept_ids),
    }
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()


def owner_document(db: Session, user_id: str, doc_id: str) -> Document:
    doc = db.scalar(select(Document).where(Document.id == doc_id, Document.owner_id == user_id))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def owned_session(db: Session, user_id: str, session_id: str, *, lock=False) -> QuizSession:
    stmt = select(QuizSession).where(QuizSession.id == session_id, QuizSession.owner_id == user_id)
    if lock: stmt = stmt.with_for_update()  # Serialize duplicate submissions on PostgreSQL.
    session = db.scalar(stmt)
    if session is None:
        raise HTTPException(status_code=404, detail="Quiz session not found")
    return session


def eligible_questions(db: Session, doc_id: str) -> list[tuple[LearningArtifact, MCQContent]]:
    # Only Quality Gate accepted MCQs are eligible. Never ingest review/rejected content.
    rows = db.scalars(select(LearningArtifact).where(
        LearningArtifact.document_id == doc_id,
        LearningArtifact.artifact_type == "mcq",
        LearningArtifact.validation_status == "accepted",
    ).order_by(LearningArtifact.created_at, LearningArtifact.id)).all()
    out = []
    seen_ids: set[str] = set()
    seen_fingerprints: set[str] = set()
    for row in rows:
        try:
            content = MCQContent.model_validate(row.candidate_json["payload"])
        except (ValueError, KeyError, TypeError):
            continue  # Corrupt or mismatched candidate does not become a quiz question.
        fingerprint = mcq_fingerprint(content)
        if content.question_id in seen_ids or fingerprint in seen_fingerprints:
            continue
        seen_ids.add(content.question_id)
        seen_fingerprints.add(fingerprint)
        out.append((row, content))
    return out


def selection(db: Session, user_id: str, doc_id: str, data: CreateQuizRequest):
    pool = eligible_questions(db, doc_id)
    # Product filtering narrows the accepted pool; AI Core's selection policy is unchanged.
    if data.concept_id:
        pool = [(artifact, question) for artifact, question in pool if data.concept_id == question.concept_ids[0]]
    elif data.topic:
        topic = _normalized_mcq_text(data.topic)
        pool = [(artifact, question) for artifact, question in pool if topic in _normalized_mcq_text(artifact.topic)]
    mastery = dict(db.execute(select(LearnerMastery.concept_id, LearnerMastery.mastery).where(
        LearnerMastery.learner_id == user_id
    )).all())
    model_pool = [RecommendationQuestion(question_id=q.question_id,
        primary_concept_id=q.concept_ids[0], concept_ids=q.concept_ids, validation_status="accepted")
        for _, q in pool]
    recommended = RecommendationService().recommend(
        RecommendationRequest(learner_id=user_id, requested_count=data.requested_count, seed=data.seed),
        model_pool, mastery,
    )
    question_map = {q.question_id: (artifact, q) for artifact, q in pool}
    return recommended, [question_map[qid] for qid in recommended.selected_question_ids]


def to_session_response(db: Session, row: QuizSession) -> QuizSessionResponse:
    entries = db.scalars(select(QuizItem).where(QuizItem.session_id == row.id).order_by(QuizItem.position)).all()
    # Strict allow-list; NEVER send JSON question payload directly before grading.
    return QuizSessionResponse(
        id=row.id, document_id=row.document_id, status=row.status,
        total_questions=row.total_questions, created_at=row.created_at,
        selection_status=row.selection_json["status"],
        selection_fallback_reasons=row.selection_json["fallback_reasons"],
        questions=[PublicQuestion(item_id=i.id, question_id=i.question_id, position=i.position,
            question_text=i.question_json["question_text"],
            options=[PublicOption.model_validate(o) for o in i.question_json["options"]])
            for i in entries],
    )


def start_quiz(db: Session, user_id: str, doc_id: str, data: CreateQuizRequest):
    doc = owner_document(db, user_id, doc_id)
    if doc.status != "processed":
        raise HTTPException(status_code=409, detail="PDF processing has not completed")
    recommendation, questions = selection(db, user_id, doc_id, data)
    if not questions:
        raise HTTPException(status_code=409, detail="No accepted MCQ questions. Generate MCQ learning artifacts first")
    row = QuizSession(owner_id=user_id, document_id=doc_id, status="in_progress",
        total_questions=len(questions), selection_json={
            "status": recommendation.status, "fallback_reasons": list(recommendation.fallback_reasons),
            "requested_counts": recommendation.requested_counts, "actual_counts": recommendation.actual_counts,
        })
    db.add(row); db.flush()
    for position, (source, question) in enumerate(questions, start=1):
        db.add(QuizItem(session_id=row.id, source_artifact_id=source.id,
            question_id=question.question_id, primary_concept_id=question.concept_ids[0],
            position=position, question_json=question.model_dump(mode="json")))
    db.commit();db.refresh(row)
    return to_session_response(db, row)


def _fingerprint(data: SubmitQuizRequest) -> str:
    # Stable order-independent submission signature, prevents redoing BKT on retries.
    pairs = sorted((a.item_id, a.selected_option_id) for a in data.answers)
    return sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()


def _result(db: Session, session: QuizSession) -> QuizResultResponse:
    items = {i.id: i for i in db.scalars(select(QuizItem).where(QuizItem.session_id == session.id)).all()}
    answers = db.scalars(select(QuizAnswer).where(QuizAnswer.session_id == session.id)).all()
    answers.sort(key=lambda answer: items[answer.item_id].position)
    return QuizResultResponse(id=session.id, document_id=session.document_id,
        total_questions=session.total_questions, correct_count=session.correct_count or 0,
        score_percent=round(100 * (session.correct_count or 0) / session.total_questions, 2),
        parameter_version=BKT_PARAMS.parameter_version,
        answers=[GradedAnswer(item_id=a.item_id, question_id=items[a.item_id].question_id,
            source_artifact_id=items[a.item_id].source_artifact_id,
            selected_option_id=a.selected_option_id,
            correct_option_id=items[a.item_id].question_json["correct_option_id"],
            is_correct=a.is_correct, explanation=items[a.item_id].question_json["explanation"],
            evidence_ids=items[a.item_id].question_json["evidence_ids"],
            concept_id=items[a.item_id].primary_concept_id,
            mastery_next=a.bkt_result_json["mastery_next"],
            mastery_category=a.bkt_result_json["mastery_category"])
            for a in answers],
    )


def submit_quiz(db: Session, user_id: str, session_id: str, data: SubmitQuizRequest):
    row = owned_session(db, user_id, session_id, lock=True)
    fingerprint = _fingerprint(data)
    if row.status == "submitted":
        if row.submission_fingerprint == fingerprint:
            return _result(db, row)  # Identical retry does NOT update mastery twice.
        raise HTTPException(status_code=409, detail="Quiz already submitted")
    items = db.scalars(select(QuizItem).where(QuizItem.session_id == row.id).order_by(QuizItem.position)).all()
    mapping = {item.id: item for item in items}
    received = {answer.item_id for answer in data.answers}
    if len(data.answers) != len(items) or len(received) != len(items) or received != set(mapping):
        raise HTTPException(status_code=422, detail="Submit exactly one answer for every quiz item")
    for answer in data.answers:
        options = {o["option_id"] for o in mapping[answer.item_id].question_json["options"]}
        if answer.selected_option_id not in options:
            raise HTTPException(status_code=422, detail="An answer refers to an unknown option")
    # In PostgreSQL serialize updates to the same learner/concept across sessions.
    # Advisory transaction locks also work if mastery row doesn't exist yet.
    concepts = sorted({item.primary_concept_id for item in items})
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        for concept_id in concepts:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                {"lock_key": f"edumind:bkt:{user_id}:{concept_id}"})
    now = datetime.now(timezone.utc)
    answers_by_id = {a.item_id: a for a in data.answers}
    correct = 0
    for item in items:
        answer = answers_by_id[item.id]
        is_correct = answer.selected_option_id == item.question_json["correct_option_id"]
        correct += int(is_correct)
        state = db.get(LearnerMastery, (user_id, item.primary_concept_id))
        prior = state.mastery if state is not None else None
        # Huy's Bayesian math. One observation updates only primary concept.
        observation = BKTObservation(observation_id=f"quiz:{row.id}:{item.id}",
            learner_id=user_id, question_id=item.question_id,
            primary_concept_id=item.primary_concept_id,
            concept_ids=tuple(item.question_json["concept_ids"]),
            is_correct=is_correct, observed_at=now, parameters=BKT_PARAMS)
        result = BKTService().update(observation, prior_mastery=prior)
        if state is None:
            db.add(LearnerMastery(learner_id=user_id, concept_id=item.primary_concept_id,
                mastery=result.mastery_next, parameter_version=result.parameter_version, updated_at=now))
            db.flush()  # Subsequent answers to same concept see this state.
        else:
            state.mastery = result.mastery_next
            state.parameter_version = result.parameter_version
            state.updated_at = now
        db.add(QuizAnswer(session_id=row.id, item_id=item.id,
            selected_option_id=answer.selected_option_id, is_correct=is_correct,
            bkt_result_json=result.model_dump(mode="json"), observed_at=now))
    row.status = "submitted";row.correct_count=correct;row.submission_fingerprint=fingerprint;row.submitted_at=now
    # ONE transaction holds answers + mastery + final session state.
    db.commit()
    return _result(db, row)


def review_targets(db: Session, user_id: str) -> list[ReviewTarget]:
    states = {state.concept_id: state for state in db.scalars(select(LearnerMastery).where(
        LearnerMastery.learner_id == user_id)).all()}
    rows = db.scalars(select(LearningArtifact).join(Document, Document.id == LearningArtifact.document_id).where(
        Document.owner_id == user_id, Document.status == "processed",
        LearningArtifact.artifact_type == "mcq", LearningArtifact.validation_status == "accepted")
        .order_by(LearningArtifact.created_at, LearningArtifact.id)).all()
    found = {}
    for row in rows:
        try:
            question = MCQContent.model_validate(row.candidate_json["payload"])
        except (KeyError, TypeError, ValueError):
            continue
        concept = question.concept_ids[0]
        state = states.get(concept)
        if state is not None:
            found.setdefault((row.document_id, concept), ReviewTarget(
                document_id=row.document_id, concept_id=concept, topic=row.topic,
                mastery=state.mastery, category=classify_mastery(state.mastery)))
    return sorted(found.values(), key=lambda item: (item.mastery, item.document_id, item.concept_id))[:24]


def list_history(db: Session, user_id: str) -> list[QuizHistoryItem]:
    rows = db.scalars(select(QuizSession).where(QuizSession.owner_id == user_id)
        .order_by(QuizSession.created_at.desc(), QuizSession.id.desc())).all()
    return [QuizHistoryItem.model_validate({k:getattr(r,k) for k in QuizHistoryItem.model_fields}) for r in rows]


def list_mastery(db: Session, user_id: str) -> list[MasteryResponse]:
    rows = db.scalars(select(LearnerMastery).where(LearnerMastery.learner_id == user_id)
        .order_by(LearnerMastery.concept_id)).all()
    return [MasteryResponse(concept_id=r.concept_id, mastery=r.mastery,
        mastery_category=classify_mastery(r.mastery), parameter_version=r.parameter_version,
        updated_at=r.updated_at) for r in rows]


def recommend_quiz(db: Session, user_id: str, doc_id: str, data: CreateQuizRequest):
    owner_document(db, user_id, doc_id)
    recommendation, _ = selection(db, user_id, doc_id, data)
    return RecommendationResponse(selected_question_ids=list(recommendation.selected_question_ids),
        status=recommendation.status, requested_counts=recommendation.requested_counts,
        actual_counts=recommendation.actual_counts,
        fallback_reasons=list(recommendation.fallback_reasons))
