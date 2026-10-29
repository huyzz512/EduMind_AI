"""V2 preview graded quiz results. New table only; does not alter BKT v1."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0009_v2_quiz_submission'
down_revision = '0008_v2_fts_index'
branch_labels = None
depends_on = None


def upgrade():
    data = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')
    op.create_table('ai_quiz_submissions_v2',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('job_id', sa.String(64), sa.ForeignKey('ai_jobs_v2.id', ondelete='CASCADE'), nullable=False),
        sa.Column('owner_id', sa.String(64), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(64), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('answers_json', data, nullable=False),
        sa.Column('result_json', data, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('job_id', 'owner_id', name='uq_v2_quiz_submission_once'))
    op.create_index('ix_v2_quiz_submission_owner', 'ai_quiz_submissions_v2', ['owner_id'])


def downgrade():
    op.drop_index('ix_v2_quiz_submission_owner', table_name='ai_quiz_submissions_v2')
    op.drop_table('ai_quiz_submissions_v2')
