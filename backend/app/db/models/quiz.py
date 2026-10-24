"""Quiz session is authoritative; frontend never receives the answer key until submit."""
from datetime import datetime
from sqlalchemy import (CheckConstraint, DateTime, Float, ForeignKey, Index, Integer,
                        String, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.db.models.common import JSON_DATA, new_id

class QuizSession(Base):
    __tablename__ = "quiz_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('in_progress','submitted')", name="ck_quiz_status"),
        Index("ix_quiz_owner_created", "owner_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress")
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # One fingerprint per completed submission -> retry is idempotent.
    submission_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    selection_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class QuizItem(Base):
    __tablename__ = "quiz_items"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_quiz_position"),
        UniqueConstraint("session_id", "question_id", name="uq_quiz_question"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    source_artifact_id: Mapped[str] = mapped_column(String(64), nullable=False)
    question_id: Mapped[str] = mapped_column(String(128), nullable=False)
    primary_concept_id: Mapped[str] = mapped_column(String(128), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # Snapshot: server-side only; contains correct_option_id and explanation.
    question_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)

class QuizAnswer(Base):
    __tablename__ = "quiz_answers"
    __table_args__ = (UniqueConstraint("session_id", "item_id", name="uq_quiz_answer_once"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[str] = mapped_column(String(64), ForeignKey("quiz_items.id", ondelete="CASCADE"), nullable=False)
    selected_option_id: Mapped[str] = mapped_column(String(128), nullable=False)
    is_correct: Mapped[bool] = mapped_column(nullable=False)
    bkt_result_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

class LearnerMastery(Base):
    __tablename__ = "learner_mastery"
    __table_args__ = (CheckConstraint("mastery >= 0 AND mastery <= 1", name="ck_mastery_probability"),)
    learner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    concept_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    mastery: Mapped[float] = mapped_column(Float, nullable=False)
    parameter_version: Mapped[str] = mapped_column(String(80), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
