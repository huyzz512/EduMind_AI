"""Backend context cache index and application-cache telemetry."""
from alembic import op
import sqlalchemy as sa

revision = "0013_llm_context_cache"
down_revision = "0012_user_token_version"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_artifacts", sa.Column("context_hash", sa.String(64), nullable=True))
    op.create_index("ix_learning_context_cache", "learning_artifacts", ["document_id", "context_hash"])
    op.add_column("ai_generation_runs_v2", sa.Column("context_hash", sa.String(64), nullable=True))
    op.create_index("ix_v2_generation_context_cache", "ai_generation_runs_v2", ["context_hash"])
    op.add_column("ai_provider_calls", sa.Column("task_type", sa.String(128), nullable=False, server_default="unknown"))
    op.add_column("ai_provider_calls", sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Existing rows describe physical calls; never turn these into cache hits.
    op.execute("UPDATE ai_provider_calls SET task_type = task")


def downgrade():
    op.drop_index("ix_v2_generation_context_cache", table_name="ai_generation_runs_v2")
    op.drop_column("ai_generation_runs_v2", "context_hash")
    op.drop_column("ai_provider_calls", "cache_hit")
    op.drop_column("ai_provider_calls", "task_type")
    op.drop_index("ix_learning_context_cache", table_name="learning_artifacts")
    op.drop_column("learning_artifacts", "context_hash")
