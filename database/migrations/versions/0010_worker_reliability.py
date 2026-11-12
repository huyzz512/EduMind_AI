"""Recoverable PDF leases and database-visible worker heartbeats. Keeps existing data."""
from alembic import op
import sqlalchemy as sa

revision = "0010_worker_reliability"
down_revision = "0009_v2_quiz_submission"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("processing_jobs", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("processing_jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column("processing_jobs", sa.Column("lease_token", sa.String(64)))
    op.add_column("processing_jobs", sa.Column("lease_until", sa.DateTime(timezone=True)))
    op.create_index("ix_processing_jobs_dispatch", "processing_jobs", ["status", "next_attempt_at", "created_at"])
    op.create_index("ix_processing_jobs_lease", "processing_jobs", ["status", "lease_until"])
    op.create_table("worker_heartbeats",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_worker_heartbeats_kind_seen", "worker_heartbeats", ["kind", "last_seen_at"])


def downgrade():
    op.drop_index("ix_worker_heartbeats_kind_seen", table_name="worker_heartbeats")
    op.drop_table("worker_heartbeats")
    op.drop_index("ix_processing_jobs_lease", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_dispatch", table_name="processing_jobs")
    for name in ("lease_until", "lease_token", "next_attempt_at", "max_attempts"):
        op.drop_column("processing_jobs", name)
