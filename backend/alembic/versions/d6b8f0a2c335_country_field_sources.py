"""where each country reference value came from

Revision ID: d6b8f0a2c335
Revises: c5a7e9f1b224
"""
import sqlalchemy as sa
from alembic import op

revision = "d6b8f0a2c335"
down_revision = "c5a7e9f1b224"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("countries", sa.Column("field_sources", sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("countries", "field_sources")
