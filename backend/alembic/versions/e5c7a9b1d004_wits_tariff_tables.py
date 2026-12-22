"""WITS MFN and lane-preferential tariff tables

Revision ID: e5c7a9b1d004
Revises: d4b6f8a0c003
"""
import sqlalchemy as sa
from alembic import op

revision = "e5c7a9b1d004"
down_revision = "d4b6f8a0c003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfn_tariffs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("importer_iso2", sa.String(2), nullable=False),
        sa.Column("hs_code", sa.String(6), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("avg_pct", sa.Float(), nullable=False),
        sa.Column("min_pct", sa.Float()),
        sa.Column("max_pct", sa.Float()),
        sa.Column("tariff_lines", sa.Integer(), server_default="0"),
        sa.Column("measure", sa.String(16), server_default="reported"),
        sa.Column("reporter_code", sa.String(8), server_default=""),
        sa.Column("source_id", sa.String(64), server_default="WITS_TRAINS"),
        sa.Column("retrieved_at", sa.String(32), server_default=""),
    )
    op.create_index("ix_mfn_lookup", "mfn_tariffs", ["importer_iso2", "hs_code"])
    op.create_table(
        "preferential_tariffs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("importer_iso2", sa.String(2), nullable=False),
        sa.Column("exporter_iso2", sa.String(2), nullable=False),
        sa.Column("hs_code", sa.String(6), nullable=False),
        sa.Column("year", sa.Integer()),
        sa.Column("tariff_type", sa.String(8), server_default="MFN"),
        sa.Column("avg_pct", sa.Float()),
        sa.Column("min_pct", sa.Float()),
        sa.Column("max_pct", sa.Float()),
        sa.Column("source_id", sa.String(64), server_default="WITS_TRAINS"),
        sa.Column("retrieved_at", sa.String(32), server_default=""),
    )
    op.create_index("ix_pref_lookup", "preferential_tariffs", ["importer_iso2", "exporter_iso2", "hs_code"])


def downgrade() -> None:
    op.drop_index("ix_pref_lookup", "preferential_tariffs")
    op.drop_table("preferential_tariffs")
    op.drop_index("ix_mfn_lookup", "mfn_tariffs")
    op.drop_table("mfn_tariffs")
