"""Revoke all bearer/browser sessions using a per-user version."""
from alembic import op
import sqlalchemy as sa

revision = "0012_user_token_version"
down_revision = "0011_provider_usage"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"))


def downgrade():
    op.drop_column("users", "token_version")
