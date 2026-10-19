"""Quiz/answers/BKT progress. One versioned migration, no Base.create_all in production."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_quiz_bkt"
down_revision = "0004_learning_artifacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    jd = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table("quiz_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer()),
        sa.Column("submission_fingerprint", sa.String(64)),
        sa.Column("selection_json", jd, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('in_progress','submitted')", name="ck_quiz_status"))
    op.create_index("ix_quiz_owner_created", "quiz_sessions", ["owner_id", "created_at"])
    op.create_table("quiz_items",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("session_id", sa.String(64), sa.ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_artifact_id", sa.String(64), nullable=False),
        sa.Column("question_id", sa.String(128), nullable=False),
        sa.Column("primary_concept_id", sa.String(128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question_json", jd, nullable=False),
        sa.UniqueConstraint("session_id", "position", name="uq_quiz_position"),
        sa.UniqueConstraint("session_id", "question_id", name="uq_quiz_question"))
    op.create_index("ix_quiz_items_session_id", "quiz_items", ["session_id"])
    op.create_table("quiz_answers",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("session_id", sa.String(64), sa.ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(64), sa.ForeignKey("quiz_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("selected_option_id", sa.String(128), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("bkt_result_json", jd, nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "item_id", name="uq_quiz_answer_once"))
    op.create_table("learner_mastery",
        sa.Column("learner_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("concept_id", sa.String(128), primary_key=True),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("parameter_version", sa.String(80), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("mastery >= 0 AND mastery <= 1", name="ck_mastery_probability"))


def downgrade() -> None:
    # WARNING: Removes stored quiz results and mastery; never run on production data casually.
    op.drop_table("learner_mastery")
    op.drop_table("quiz_answers")
    op.drop_index("ix_quiz_items_session_id", table_name="quiz_items")
    op.drop_table("quiz_items")
    op.drop_index("ix_quiz_owner_created", table_name="quiz_sessions")
    op.drop_table("quiz_sessions")
