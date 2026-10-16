"""Create durable vectors with model identity; never rewrite previous migrations.

Revision ID: 0003_chunk_embeddings
Revises: 0002_user_role
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.db.models.chunk_embedding import Vector1024

revision = "0003_chunk_embeddings"
down_revision = "0002_user_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # B3 already enabled pgvector extension; idempotently ensure it exists.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "chunk_embeddings",
        sa.Column("chunk_id", sa.String(128), sa.ForeignKey("source_chunks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("index_key", sa.String(64), primary_key=True),
        sa.Column("metadata_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("embedding", Vector1024().with_variant(sa.JSON(), "sqlite"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_chunk_embeddings_index_key", "chunk_embeddings", ["index_key"])
    # Exact search first. Do not add HNSW before measuring the pilot workload.


def downgrade() -> None:
    # WARNING: deletes indexed vectors; do not run on a populated database.
    op.drop_index("ix_chunk_embeddings_index_key", table_name="chunk_embeddings")
    op.drop_table("chunk_embeddings")
