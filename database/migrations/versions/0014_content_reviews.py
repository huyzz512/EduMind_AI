"""Human-in-the-loop proposals, moderation and published correction-note versions."""
from alembic import op
import sqlalchemy as sa

revision = "0014_content_reviews"
down_revision = "0013_llm_context_cache"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("content_reviews",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_id", sa.String(64), sa.ForeignKey("learning_artifacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reporter_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("client_request_id", sa.String(64), nullable=False),
        sa.Column("source_revision", sa.String(64), nullable=False),
        sa.Column("target_revision", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("suggestion", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("verified_note", sa.Text()),
        sa.Column("published_version", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("reporter_id", "client_request_id", name="uq_review_client_request"),
        sa.UniqueConstraint("artifact_id", "published_version", name="uq_review_published_version"),
        sa.CheckConstraint("status IN ('pending','verified','dismissed')", name="ck_content_review_status"),
        sa.CheckConstraint("reason IN ('knowledge_error','text_formula_error','ambiguous_answer')", name="ck_content_review_reason"))
    op.create_index("ix_content_reviews_document_id", "content_reviews", ["document_id"])
    op.create_index("ix_content_reviews_artifact_id", "content_reviews", ["artifact_id"])


def downgrade():
    op.drop_table("content_reviews")
