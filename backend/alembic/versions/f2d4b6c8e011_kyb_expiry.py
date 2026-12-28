"""KYB verification expiry

Revision ID: f2d4b6c8e011
Revises: e1c3a5b7d010
"""
import sqlalchemy as sa
from alembic import op

revision = "f2d4b6c8e011"
down_revision = "e1c3a5b7d010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("companies", sa.Column("kyb_valid_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("companies", "kyb_valid_until")
