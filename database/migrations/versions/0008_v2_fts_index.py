"""Add a SQL FTS expression index; retrieval still enforces owner_id on joins.

No v1 data mutation, existing PostgreSQL documents remain unchanged.
"""
from alembic import op

revision = '0008_v2_fts_index'
down_revision = '0007_v2_worker_queue'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE INDEX IF NOT EXISTS ix_v2_chunks_fts_simple ON source_chunks USING GIN (to_tsvector('simple'::regconfig, coalesce(text, '')))")


def downgrade():
    op.execute('DROP INDEX IF EXISTS ix_v2_chunks_fts_simple')
