"""notes on cached lane tariffs (US chapter 99 references)

Revision ID: c5a7e9f1b224
Revises: b4f6d8e0a113
"""
import sqlalchemy as sa
from alembic import op

revision = "c5a7e9f1b224"
down_revision = "b4f6d8e0a113"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("preferential_tariffs", sa.Column("notes", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("preferential_tariffs", "notes")
