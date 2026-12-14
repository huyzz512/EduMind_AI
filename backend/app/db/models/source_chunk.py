from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.storage_types import SourceText
from app.db.models.common import JSON_DATA


class SourceChunk(Base):
    """Lưu SourceChunk do AI Core tạo ra; chunk_id giữ nguyên, không tạo lại ID."""

    __tablename__ = "source_chunks"
    __table_args__ = (
        CheckConstraint("page_from >= 1", name="ck_source_chunks_page_from"),
        CheckConstraint("page_to >= page_from", name="ck_source_chunks_page_range"),
        CheckConstraint("chunk_index >= 0", name="ck_source_chunks_index"),
        CheckConstraint("token_count IS NULL OR token_count > 0", name="ck_source_chunks_token_count"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)  # AI chunk_id
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(SourceText(), nullable=False)
    heading: Mapped[str | None] = mapped_column(String(512))
    section: Mapped[str | None] = mapped_column(String(512))
    page_from: Mapped[int] = mapped_column(Integer, nullable=False)
    page_to: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_block_ids: Mapped[list] = mapped_column(JSON_DATA, nullable=False, default=list)
    # Ánh xạ về trang + block + offsets thô: không làm mất provenance.
    source_spans: Mapped[list] = mapped_column(JSON_DATA, nullable=False, default=list)
    token_count: Mapped[int | None] = mapped_column(Integer)
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    dataset_version: Mapped[str] = mapped_column(String(80), nullable=False, default="unspecified")
    pipeline_version: Mapped[str] = mapped_column(String(80), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(80), nullable=False)
    tokenizer_version: Mapped[str] = mapped_column(String(80), nullable=False)

    document: Mapped["Document"] = relationship(back_populates="chunks")
