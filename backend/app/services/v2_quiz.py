"""Secure, owner-scoped assessment for accepted AI Core v2 MCQ jobs.

No answer key is returned before submission. Results are persisted and
idempotent; this preview does NOT update the v1 BKT/mastery model.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AIJobV2, AIGenerationRunV2, AIQuizSubmissionV2
from app.services.v2_generation import public_generation
from edumind_ai_core.v2.contracts import GenerationOutput, MCQPayload


class QuizV2Error(ValueError):
    pass


def accepted_quiz_items(db: Session, job: AIJobV2) -> dict[str, object]:
    """Recheck the same accepted/publication gate before retrieving private keys."""
    if job.status != "completed" or job.job_type != "learning_generate":
        raise QuizV2Error("quiz_not_ready")
    public = public_generation(db, job)
    if public.get("status") != "completed":
        raise QuizV2Error("stale_or_unavailable")
    allowed = {a["artifact_id"] for a in public.get("artifacts", []) if a.get("kind") == "mcq"}
    run = db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == job.id))
    if run is None or not allowed:
        raise QuizV2Error("no_accepted_questions")
    items: dict[str, object] = {}
    for raw in run.artifact_json.get("outputs", []):
        try:
            result = GenerationOutput.model_validate(raw)
            if result.artifact.artifact_id not in allowed or not isinstance(result.artifact.payload, MCQPayload):
                continue
            for question in result.artifact.payload.items:
                if question.item_id in items:
                    raise QuizV2Error("duplicate_question_id")
                items[question.item_id] = question
        except (TypeError, ValueError) as error:
            if isinstance(error, QuizV2Error):
                raise
            # Corrupt or unverified outputs are never assessed.
            continue
    if not items:
        raise QuizV2Error("no_accepted_questions")
    return items


def quiz_result(db: Session, job: AIJobV2) -> dict | None:
    # Do not return an old result if document changed, or gate is no longer valid.
    accepted_quiz_items(db, job)
    submission = db.scalar(select(AIQuizSubmissionV2).where(
        AIQuizSubmissionV2.job_id == job.id, AIQuizSubmissionV2.owner_id == job.owner_id))
    return submission.result_json if submission else None


def submit_quiz(db: Session, job: AIJobV2, answers: list[dict]) -> dict:
    questions = accepted_quiz_items(db, job)
    submitted = {a["item_id"]: a["selected_option_id"] for a in answers}
    if (not answers or len(submitted) != len(answers) or set(submitted) != set(questions)):
        raise QuizV2Error("all_questions_required_once")
    for qid, answer in submitted.items():
        if answer not in {option.option_id for option in questions[qid].options}:
            raise QuizV2Error("invalid_option")
    ordered = {qid: submitted[qid] for qid in sorted(submitted)}
    stored = db.scalar(select(AIQuizSubmissionV2).where(
        AIQuizSubmissionV2.job_id == job.id, AIQuizSubmissionV2.owner_id == job.owner_id))
    if stored:
        if stored.answers_json != ordered:
            raise QuizV2Error("quiz_already_submitted")
        return stored.result_json
    graded = [{"item_id": qid, "selected_option_id": selected,
               "correct_option_id": questions[qid].correct_option_id,
               "is_correct": selected == questions[qid].correct_option_id,
               "explanation": questions[qid].explanation}
              for qid, selected in ordered.items()]
    count = sum(1 for row in graded if row["is_correct"])
    result = {"job_id": job.id, "document_id": job.document_id,
              "total_questions": len(graded), "correct_count": count,
              "score_percent": round(100 * count / len(graded), 2),
              "answers": graded, "mode": "v2_preview", "bkt_updated": False}
    db.add(AIQuizSubmissionV2(job_id=job.id, owner_id=job.owner_id,
                               document_id=job.document_id, answers_json=ordered, result_json=result))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        stored = db.scalar(select(AIQuizSubmissionV2).where(
            AIQuizSubmissionV2.job_id == job.id, AIQuizSubmissionV2.owner_id == job.owner_id))
        if stored and stored.answers_json == ordered:
            return stored.result_json
        raise QuizV2Error("quiz_already_submitted") from None
    return result
