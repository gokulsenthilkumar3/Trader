"""HS2022 <-> HS2017 concordance

Revision ID: b8f0d2e4a007
Revises: a7e9c1d3f006
"""
import sqlalchemy as sa
from alembic import op

revision = "b8f0d2e4a007"
down_revision = "a7e9c1d3f006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hs_concordance",
        sa.Column("hs2022", sa.String(6), primary_key=True),
        sa.Column("hs2017", sa.String(6), primary_key=True),
    )
    op.create_index("ix_hs_concordance_hs2017", "hs_concordance", ["hs2017"])


def downgrade() -> None:
    op.drop_index("ix_hs_concordance_hs2017", table_name="hs_concordance")
    op.drop_table("hs_concordance")
