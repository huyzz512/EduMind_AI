"""V2 platform persistence. No v2 generation is served until all release gates pass."""
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.db.models.common import JSON_DATA, new_id

class DocumentAIState(Base):
    __tablename__ = "document_ai_states"
    __table_args__ = (UniqueConstraint("document_id", "preparation_key", name="uq_v2_preparation_identity"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    document_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    preparation_key: Mapped[str] = mapped_column(String(64), nullable=False)
    contract_version: Mapped[str] = mapped_column(String(24), nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    preparation_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class KnowledgeUnitV2(Base):
    __tablename__ = "knowledge_units_v2"
    __table_args__ = (UniqueConstraint("state_id", "unit_id", name="uq_v2_unit_identity"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    state_id: Mapped[str] = mapped_column(String(64), ForeignKey("document_ai_states.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_id: Mapped[str] = mapped_column(String(128), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)

class EvidenceReferenceV2(Base):
    __tablename__ = "evidence_references_v2"
    __table_args__ = (UniqueConstraint("state_id", "evidence_id", name="uq_v2_evidence_identity"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    state_id: Mapped[str] = mapped_column(String(64), ForeignKey("document_ai_states.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(128), nullable=False)
    quote_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)

class AIJobV2(Base):
    __tablename__ = "ai_jobs_v2"
    __table_args__ = (
        UniqueConstraint("owner_id", "document_id", "request_hash", name="uq_v2_job_idempotency"),
        CheckConstraint("status IN ('queued','running','completed','failed','cancelled')", name="ck_v2_job_status"),
        CheckConstraint("progress_percent >= 0 AND progress_percent <= 100", name="ck_v2_job_progress"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    current_stage: Mapped[str | None] = mapped_column(String(64))
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    # V2 Stage 2: PostgreSQL is the durable queue. Redis only wakes workers.
    request_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    result_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[str | None] = mapped_column(String(64))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class AIGenerationRunV2(Base):
    __tablename__ = "ai_generation_runs_v2"
    __table_args__ = (UniqueConstraint("job_id", name="uq_v2_generation_job"),
                      Index("ix_v2_generation_context_cache", "context_hash"))
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(String(64), ForeignKey("ai_jobs_v2.id", ondelete="CASCADE"), nullable=False)
    context_hash: Mapped[str | None] = mapped_column(String(64))
    state_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("document_ai_states.id", ondelete="SET NULL"))
    artifact_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    validation_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)
    provider_runs_json: Mapped[list] = mapped_column(JSON_DATA, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AIQuizSubmissionV2(Base):
    """One graded submission per owner/job, committed atomically with shared BKT state."""
    __tablename__ = "ai_quiz_submissions_v2"
    __table_args__ = (UniqueConstraint("job_id", "owner_id", name="uq_v2_quiz_submission_once"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(String(64), ForeignKey("ai_jobs_v2.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    answers_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    result_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
