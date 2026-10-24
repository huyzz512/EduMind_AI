"""Persistent dense vectors. In PostgreSQL the column is vector(1024).

SQLite JSON variant exists *only* for isolated tests (never for deployment).
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from app.db.base import Base
from app.db.models.common import JSON_DATA


class Vector1024(UserDefinedType):
    """PostgreSQL pgvector type without downloading a second embedding library."""
    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector(1024)"

    def bind_processor(self, dialect):
        def convert(value):
            if value is None:
                return None
            # Database receives the Postgres vector text representation.
            return "[" + ",".join(format(float(item), ".12g") for item in value) + "]"
        return convert

    def result_processor(self, dialect, coltype):
        def convert(value):
            if value is None:
                return None
            if isinstance(value, str):
                return [float(x) for x in value.strip("[]").split(",")]
            return [float(x) for x in value]
        return convert


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"

    # Composite PK permits multiple model revisions without mixing their vectors.
    chunk_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("source_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    index_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Full model identity: id, revision, fingerprint, metric, normalization, mode.
    metadata_json: Mapped[dict] = mapped_column(JSON_DATA, nullable=False)
    embedding: Mapped[list] = mapped_column(
        Vector1024().with_variant(JSON(), "sqlite"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
