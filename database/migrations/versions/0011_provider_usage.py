"""Metadata-only physical AI call journal; keeps existing artifacts and jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0011_provider_usage"
down_revision = "0010_worker_reliability"
branch_labels = None
depends_on = None


def upgrade():
    columns = [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("job_id", sa.String(64), sa.ForeignKey("ai_jobs_v2.id", ondelete="SET NULL")),
        sa.Column("origin", sa.String(32), nullable=False),
        sa.Column("job_attempt", sa.Integer()),
        sa.Column("operation", sa.String(32), nullable=False),
        sa.Column("task", sa.String(128), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("prompt_version", sa.String(128)),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("http_status", sa.Integer()),
        sa.Column("error_code", sa.String(96)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]
    columns += [sa.Column(name, sa.BigInteger()) for name in (
        "input_tokens", "output_tokens", "total_tokens", "cached_input_tokens", "thinking_tokens", "counted_tokens")]
    op.create_table("ai_provider_calls", *columns,
        sa.CheckConstraint("status IN ('succeeded','failed')", name="ck_provider_call_status"),
        sa.CheckConstraint("operation IN ('generate','count_tokens')", name="ck_provider_call_operation"))
    op.create_index("ix_ai_provider_calls_created", "ai_provider_calls", ["created_at"])
    op.create_index("ix_ai_provider_calls_owner_created", "ai_provider_calls", ["owner_id", "created_at"])
    op.create_index("ix_ai_provider_calls_job", "ai_provider_calls", ["job_id"])


def downgrade():
    op.drop_table("ai_provider_calls")
