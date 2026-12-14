from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.storage_types import SourceText
from app.db.models.common import new_id, JSON_DATA


class DocumentPage(Base):
    """Lưu raw_text và cleaned_text riêng; AI đánh số trang bắt đầu từ 1."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_document_pages_doc_page"),
        CheckConstraint("page_number >= 1", name="ck_document_pages_number"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(SourceText(), nullable=False, default="")
    cleaned_text: Mapped[str | None] = mapped_column(SourceText(), nullable=True)
    needs_ocr: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    parser_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # metadata bất thường của parser: warning, lỗi, box... không suy đoán dữ liệu.
    diagnostics: Mapped[dict] = mapped_column(JSON_DATA, nullable=False, default=dict)

    document: Mapped["Document"] = relationship(back_populates="pages")
