"""non-tariff measure profiles by importer and sector

Revision ID: a7c9e1f3b446
Revises: d6b8f0a2c335
"""
import sqlalchemy as sa
from alembic import op

revision = "a7c9e1f3b446"
down_revision = "d6b8f0a2c335"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ntm_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("importer_iso2", sa.String(2), nullable=False),
        sa.Column("sector", sa.String(32), nullable=False),
        sa.Column("ntm_code", sa.String(1), nullable=False),
        sa.Column("frequency_pct", sa.Float(), nullable=True),
        sa.Column("coverage_pct", sa.Float(), nullable=True),
        sa.Column("affected_products", sa.Integer(), nullable=True),
        sa.Column("data_year", sa.Integer(), nullable=True),
        sa.Column("source_id", sa.String(64), nullable=False, server_default="UNCTAD_TRAINS_NTM"),
    )
    op.create_index("ix_ntm_lookup", "ntm_profiles", ["importer_iso2", "sector"])


def downgrade() -> None:
    op.drop_index("ix_ntm_lookup", table_name="ntm_profiles")
    op.drop_table("ntm_profiles")
