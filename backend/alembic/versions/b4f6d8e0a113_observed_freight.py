"""observed freight charges from US Census import files

Revision ID: b4f6d8e0a113
Revises: a3e5c7d9f012
"""
import sqlalchemy as sa
from alembic import op

revision = "b4f6d8e0a113"
down_revision = "a3e5c7d9f012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "observed_freight",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("origin_iso2", sa.String(2), nullable=False),
        sa.Column("hs_code", sa.String(6), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("usd_per_kg", sa.Float, nullable=False),
        sa.Column("charges_pct_of_value", sa.Float, nullable=False),
        sa.Column("weight_kg", sa.Float, nullable=False),
        sa.Column("value_usd", sa.Float, nullable=False),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("source_id", sa.String(32), nullable=False, server_default="US_CENSUS_IMPORT_CHARGES"),
    )
    op.create_index("ix_observed_freight_lane", "observed_freight", ["origin_iso2", "hs_code", "mode"])


def downgrade() -> None:
    op.drop_index("ix_observed_freight_lane", table_name="observed_freight")
    op.drop_table("observed_freight")
