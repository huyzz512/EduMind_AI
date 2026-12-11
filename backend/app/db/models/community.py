"""Opt-in, immutable teaching snapshots. Private PDFs never become public documents."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.db.models.common import JSON_DATA, new_id


class CommunitySet(Base):
    __tablename__ = "community_sets"
    __table_args__ = (UniqueConstraint("document_id", name="uq_community_document"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    source_revisions: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    # Contains the answer key: never serialize this field directly.
    snapshot_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CommunityVote(Base):
    __tablename__ = "community_votes"
    set_id: Mapped[str] = mapped_column(String(64), ForeignKey("community_sets.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class CommunityStudy(Base):
    __tablename__ = "community_studies"
    set_id: Mapped[str] = mapped_column(String(64), ForeignKey("community_sets.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
