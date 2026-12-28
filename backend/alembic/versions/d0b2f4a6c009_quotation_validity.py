"""quotation validity date

Revision ID: d0b2f4a6c009
Revises: c9a1e3f5b008
"""
import sqlalchemy as sa
from alembic import op

revision = "d0b2f4a6c009"
down_revision = "c9a1e3f5b008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("quotations", sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("quotations", "valid_until")
