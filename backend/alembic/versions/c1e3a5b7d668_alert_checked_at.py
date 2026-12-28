"""when each alert rule was last checked (claimed by the background sweep)

Revision ID: c1e3a5b7d668
Revises: b8d0f2a4c557
"""
import sqlalchemy as sa
from alembic import op

revision = "c1e3a5b7d668"
down_revision = "b8d0f2a4c557"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_rules", sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("alert_rules", "checked_at")
