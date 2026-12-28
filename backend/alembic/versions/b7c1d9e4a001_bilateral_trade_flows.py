"""bilateral trade flows

Revision ID: b7c1d9e4a001
Revises: 3f338bf108c3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b7c1d9e4a001"
down_revision: Union[str, Sequence[str], None] = "3f338bf108c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bilateral_trade_flows",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reporter_iso2", sa.String(length=2), nullable=False),
        sa.Column("partner_iso2", sa.String(length=2), nullable=False),
        sa.Column("hs_code", sa.String(length=12), nullable=False),
        sa.Column("period", sa.String(length=16), nullable=False),
        sa.Column("trade_value_usd", sa.Float(), nullable=False),
        sa.Column("has_trade", sa.Boolean(), nullable=False),
        sa.Column("net_weight_kg", sa.Float(), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("retrieved_at", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["reporter_iso2"], ["countries.iso2"]),
        sa.ForeignKeyConstraint(["partner_iso2"], ["countries.iso2"]),
        sa.ForeignKeyConstraint(["hs_code"], ["hs_codes.code"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bilateral_trade_flows_reporter_iso2", "bilateral_trade_flows", ["reporter_iso2"])
    op.create_index("ix_bilateral_trade_flows_partner_iso2", "bilateral_trade_flows", ["partner_iso2"])
    op.create_index("ix_bilateral_trade_flows_hs_code", "bilateral_trade_flows", ["hs_code"])
    op.create_index("ix_bilateral_trade_flows_is_active", "bilateral_trade_flows", ["is_active"])
    op.create_index("ix_bilateral_lookup", "bilateral_trade_flows", ["partner_iso2", "hs_code", "period"])
    op.create_index(
        "uq_bilateral_version", "bilateral_trade_flows",
        ["reporter_iso2", "partner_iso2", "hs_code", "period", "version"], unique=True,
    )


def downgrade() -> None:
    op.drop_table("bilateral_trade_flows")
