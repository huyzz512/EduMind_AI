"""Learning artifacts + Quality Gate audit. Revision 0004, follows Step 7."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_learning_artifacts"
down_revision = "0003_chunk_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing PDF, users and vector tables are NOT changed.
    data_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "learning_artifacts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_id", sa.String(128), nullable=False),
        sa.Column("artifact_type", sa.String(32), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("validation_status", sa.String(24), nullable=False),
        sa.Column("topic", sa.String(200), nullable=False),
        sa.Column("query", sa.String(1000), nullable=False),
        sa.Column("candidate_json", data_type, nullable=False),
        sa.Column("quality_json", data_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("document_id", "candidate_id", "mode", name="uq_learning_doc_candidate_mode"),
    )
    op.create_index("ix_learning_document", "learning_artifacts", ["document_id"])


def downgrade() -> None:
    # DANGER: This deletes learning artifacts and review results.
    op.drop_index("ix_learning_document", table_name="learning_artifacts")
    op.drop_table("learning_artifacts")
