"""AI Pipeline v2 persistence foundation; no automatic rollout."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "0006_v2_platform_foundation"
down_revision = "0005_quiz_bkt"
branch_labels = None
depends_on = None

def upgrade():
    jd = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table("document_ai_states",
        sa.Column("id",sa.String(64),primary_key=True),
        sa.Column("document_id",sa.String(64),sa.ForeignKey("documents.id",ondelete="CASCADE"),nullable=False),
        sa.Column("document_hash",sa.String(64),nullable=False),
        sa.Column("preparation_key",sa.String(64),nullable=False),
        sa.Column("contract_version",sa.String(24),nullable=False),
        sa.Column("pipeline_version",sa.String(24),nullable=False),
        sa.Column("status",sa.String(24),nullable=False),
        sa.Column("preparation_json",jd,nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("document_id","preparation_key",name="uq_v2_preparation_identity"))
    op.create_index("ix_document_ai_states_document_id","document_ai_states",["document_id"])
    for tab,ident,hashcol,uniq in [("knowledge_units_v2","unit_id","content_hash","uq_v2_unit_identity"),("evidence_references_v2","evidence_id","quote_hash","uq_v2_evidence_identity")]:
        op.create_table(tab,
            sa.Column("id",sa.String(64),primary_key=True),
            sa.Column("state_id",sa.String(64),sa.ForeignKey("document_ai_states.id",ondelete="CASCADE"),nullable=False),
            sa.Column(ident,sa.String(128),nullable=False),sa.Column(hashcol,sa.String(64),nullable=False),
            sa.Column("payload_json",jd,nullable=False),
            sa.UniqueConstraint("state_id",ident,name=uniq))
        op.create_index("ix_"+tab+"_state_id",tab,["state_id"])
    op.create_table("ai_jobs_v2",
        sa.Column("id",sa.String(64),primary_key=True),
        sa.Column("owner_id",sa.String(64),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("document_id",sa.String(64),sa.ForeignKey("documents.id",ondelete="CASCADE"),nullable=False),
        sa.Column("request_hash",sa.String(64),nullable=False),
        sa.Column("job_type",sa.String(32),nullable=False),
        sa.Column("status",sa.String(24),nullable=False),
        sa.Column("current_stage",sa.String(64)),
        sa.Column("progress_percent",sa.Integer(),nullable=False),sa.Column("attempts",sa.Integer(),nullable=False),
        sa.Column("error_json",jd,nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("owner_id","document_id","request_hash",name="uq_v2_job_idempotency"),
        sa.CheckConstraint("status IN ('queued','running','completed','failed','cancelled')",name="ck_v2_job_status"),
        sa.CheckConstraint("progress_percent >= 0 AND progress_percent <= 100",name="ck_v2_job_progress"))
    op.create_index("ix_ai_jobs_v2_owner_id","ai_jobs_v2",["owner_id"])
    op.create_index("ix_ai_jobs_v2_document_id","ai_jobs_v2",["document_id"])
    op.create_table("ai_generation_runs_v2",
        sa.Column("id",sa.String(64),primary_key=True),
        sa.Column("job_id",sa.String(64),sa.ForeignKey("ai_jobs_v2.id",ondelete="CASCADE"),nullable=False),
        sa.Column("state_id",sa.String(64),sa.ForeignKey("document_ai_states.id",ondelete="SET NULL")),
        sa.Column("artifact_json",jd,nullable=False),sa.Column("validation_json",jd,nullable=False),
        sa.Column("provider_runs_json",jd,nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("job_id",name="uq_v2_generation_job"))

def downgrade():
    for tab in ["ai_generation_runs_v2","ai_jobs_v2","evidence_references_v2","knowledge_units_v2","document_ai_states"]:
        op.drop_table(tab)
