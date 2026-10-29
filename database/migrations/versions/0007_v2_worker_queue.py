"""Durable v2 worker leases, retry/backoff, cancellation and safe request metadata.

Requires 0006. No changes to v1; do not downgrade with running jobs.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_v2_worker_queue"
down_revision = "0006_v2_platform_foundation"
branch_labels = None
depends_on = None

def upgrade():
    jd = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    for col in (
        sa.Column("request_json", jd, nullable=False, server_default="{}"),
        sa.Column("result_json", jd, nullable=False, server_default="{}"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("lease_token", sa.String(64)),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
    ):
        op.add_column("ai_jobs_v2", col)
    op.create_index("ix_v2_jobs_dispatch", "ai_jobs_v2", ["status", "next_attempt_at", "created_at"])
    op.create_index("ix_v2_jobs_lease", "ai_jobs_v2", ["status", "lease_until"])

def downgrade():
    op.drop_index("ix_v2_jobs_lease", table_name="ai_jobs_v2")
    op.drop_index("ix_v2_jobs_dispatch", table_name="ai_jobs_v2")
    for name in ("cancel_requested", "lease_token", "lease_until", "next_attempt_at",
                 "retry_count", "max_attempts", "result_json", "request_json"):
        op.drop_column("ai_jobs_v2", name)
