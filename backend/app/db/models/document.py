from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import new_id


class Document(Base):
    """Metadata PDF. File thật để tại storage, không chép binary PDF vào DB."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("page_count IS NULL OR page_count > 0", name="ck_documents_page_count"),
        CheckConstraint(
            "status IN ('uploaded','processing','processed','needs_ocr','failed')",
            name="ck_documents_status",
        ),
        Index("ix_documents_owner_id", "owner_id"),
    )

    # AI nhận document_id dạng string; không tự ép sang SQL integer ID.
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(80), nullable=False, default="unspecified", server_default="unspecified")
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded", server_default="uploaded")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    owner: Mapped["User"] = relationship(back_populates="documents")
    pages: Mapped[list["DocumentPage"]] = relationship(back_populates="document", passive_deletes=True)
    chunks: Mapped[list["SourceChunk"]] = relationship(back_populates="document", passive_deletes=True)
    jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="document", passive_deletes=True)
