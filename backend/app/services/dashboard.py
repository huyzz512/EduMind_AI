"""Read-only dashboard aggregation. Quiz grading and BKT math remain in Step 9 / AI Core."""
from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from edumind_ai_core.bkt.engine import classify_mastery
from app.db.models import Document
from app.db.models.quiz import QuizSession, LearnerMastery
from app.schemas.dashboard import (
    DashboardSummary, DashboardQuizPoint, DashboardMasteryCounts,
    DashboardWeakConcept, DashboardResponse,
)


def get_student_dashboard(db: Session, user_id: str, recent_limit: int = 12) -> DashboardResponse:
    """Aggregate only rows owned by the JWT user. Never write to the database."""
    # Document statistics are private: do not count other users' PDFs.
    total_documents, processed_documents = db.execute(
        select(
            func.count(Document.id),
            func.count(Document.id).filter(Document.status == "processed"),
        ).where(Document.owner_id == user_id)
    ).one()

    # Only submitted QuizSessions are included. In-progress work is NOT a score.
    # Join ownership of BOTH the session and source PDF (defense in depth).
    valid_quizzes = (
        QuizSession.owner_id == user_id,
        Document.owner_id == user_id,
        QuizSession.status == "submitted",
        QuizSession.correct_count.is_not(None),
        QuizSession.submitted_at.is_not(None),
        QuizSession.total_questions > 0,
    )
    completed, total_answered, total_correct, average_ratio = db.execute(
        select(
            func.count(QuizSession.id),
            func.coalesce(func.sum(QuizSession.total_questions), 0),
            func.coalesce(func.sum(QuizSession.correct_count), 0),
            func.avg(1.0 * QuizSession.correct_count / QuizSession.total_questions),
        ).join(Document, Document.id == QuizSession.document_id)
         .where(*valid_quizzes)
    ).one()
    total_answered, total_correct = int(total_answered), int(total_correct)
    accuracy = round(100.0 * total_correct / total_answered, 2) if total_answered else None
    average = round(100.0 * average_ratio, 2) if average_ratio is not None else None

    # Most recent N submitted sessions; score trend reverses these into time order.
    recent_rows = db.execute(
        select(QuizSession, Document.original_filename)
        .join(Document, Document.id == QuizSession.document_id)
        .where(*valid_quizzes)
        .order_by(QuizSession.submitted_at.desc(), QuizSession.id.desc())
        .limit(recent_limit)
    ).all()
    recent = [
        DashboardQuizPoint(
            session_id=row.id, document_id=row.document_id,
            document_name=filename, submitted_at=row.submitted_at,
            correct_count=row.correct_count,
            total_questions=row.total_questions,
            score_percent=round(100.0 * row.correct_count / row.total_questions, 2),
        )
        for row, filename in recent_rows
    ]

    # AI Core defines the category policy, not the frontend.
    states = db.scalars(
        select(LearnerMastery).where(LearnerMastery.learner_id == user_id)
        .order_by(LearnerMastery.mastery.asc(), LearnerMastery.concept_id.asc())
    ).all()
    counts = {"weak": 0, "medium": 0, "strong": 0}
    for state in states:
        counts[classify_mastery(state.mastery)] += 1
    focus = [
        DashboardWeakConcept(
            concept_id=row.concept_id,
            mastery=row.mastery,
            category=classify_mastery(row.mastery),
            updated_at=row.updated_at,
        ) for row in states[:8]
    ]
    return DashboardResponse(
        summary=DashboardSummary(
            total_documents=int(total_documents),
            processed_documents=int(processed_documents),
            completed_quizzes=int(completed),
            total_questions_answered=total_answered,
            correct_answers=total_correct,
            accuracy_percent=accuracy,
            average_quiz_score_percent=average,
            latest_quiz_score_percent=recent[0].score_percent if recent else None,
        ),
        score_trend=list(reversed(recent)),
        recent_quizzes=recent,
        mastery_distribution=DashboardMasteryCounts(**counts, total=len(states)),
        focus_concepts=focus,
        bkt_parameter_versions=sorted({s.parameter_version for s in states}),
        generated_at=datetime.now(timezone.utc),
    )
