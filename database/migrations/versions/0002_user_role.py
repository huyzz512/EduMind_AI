"""Add role to existing user accounts (default user).

Revision ID: 0002_user_role
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_user_role"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing accounts receive 'user'; no automatic admin privileges.
    op.add_column(
        "users",
        sa.Column(
            "role", sa.String(length=20), nullable=False,
            server_default="user",
        ),
    )


def downgrade() -> None:
    # Do not run downgrade on a production database without a backup.
    op.drop_column("users", "role")
