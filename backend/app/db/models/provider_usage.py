"""Metadata-only usage journal; independent of job/result transactions."""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AIProviderCall(Base):
    __tablename__ = "ai_provider_calls"
    __table_args__ = (
        Index("ix_ai_provider_calls_created", "created_at"),
        Index("ix_ai_provider_calls_owner_created", "owner_id", "created_at"),
        Index("ix_ai_provider_calls_job", "job_id"),
        CheckConstraint("status IN ('succeeded','failed')", name="ck_provider_call_status"),
        CheckConstraint("operation IN ('generate','count_tokens')", name="ck_provider_call_operation"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id", ondelete="SET NULL"))
    document_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("documents.id", ondelete="SET NULL"))
    job_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("ai_jobs_v2.id", ondelete="SET NULL"))
    origin: Mapped[str] = mapped_column(String(32), nullable=False)
    job_attempt: Mapped[int | None] = mapped_column(Integer)
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    task: Mapped[str] = mapped_column(String(128), nullable=False)
    task_type: Mapped[str] = mapped_column(String(128), nullable=False, default="unknown", server_default="unknown")
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(String(128))
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(96))
    input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    output_tokens: Mapped[int | None] = mapped_column(BigInteger)
    total_tokens: Mapped[int | None] = mapped_column(BigInteger)
    cached_input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    thinking_tokens: Mapped[int | None] = mapped_column(BigInteger)
    counted_tokens: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
