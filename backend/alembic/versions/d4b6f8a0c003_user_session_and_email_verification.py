"""user token_version (session revocation) and email verification timestamp

Revision ID: d4b6f8a0c003
Revises: c3a5e7f9b002
"""
import sqlalchemy as sa
from alembic import op

revision = "d4b6f8a0c003"
down_revision = "c3a5e7f9b002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("organization_users") as b:
        b.add_column(sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("organization_users") as b:
        b.drop_column("email_verified_at")
        b.drop_column("token_version")
