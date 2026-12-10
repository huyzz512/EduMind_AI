"""Store AI-generated learning content AND its unmodified Quality Gate decision.

Never treat fixture output or rejected drafts as approved educational content.
"""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.db.models.common import JSON_DATA, new_id

class LearningArtifact(Base):
    __tablename__ = "learning_artifacts"
    __table_args__ = (
        UniqueConstraint("document_id", "candidate_id", "mode", name="uq_learning_doc_candidate_mode"),
        Index("ix_learning_document", "document_id"),
        Index("ix_learning_context_cache", "document_id", "context_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(128), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    query: Mapped[str] = mapped_column(String(1000), nullable=False)
    context_hash: Mapped[str | None] = mapped_column(String(64))
    # Full candidate + report retained for audit, including rejected ones.
    candidate_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    quality_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
