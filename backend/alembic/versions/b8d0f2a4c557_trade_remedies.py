"""anti-dumping, countervailing and additional duties

Revision ID: b8d0f2a4c557
Revises: a7c9e1f3b446
"""
import sqlalchemy as sa
from alembic import op

revision = "b8d0f2a4c557"
down_revision = "a7c9e1f3b446"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trade_remedies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("importer_area", sa.String(8), nullable=False),
        sa.Column("origin_iso2", sa.String(2), nullable=False),
        sa.Column("hs_code", sa.String(6), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("min_pct", sa.Float(), nullable=True),
        sa.Column("max_pct", sa.Float(), nullable=True),
        sa.Column("has_specific_duty", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cn_codes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("legal_base", sa.String(255), nullable=True),
        sa.Column("source_id", sa.String(64), nullable=False, server_default="EU_TARIC_TRADE_REMEDIES"),
    )
    op.create_index("ix_remedy_lookup", "trade_remedies", ["importer_area", "origin_iso2", "hs_code"])


def downgrade() -> None:
    op.drop_index("ix_remedy_lookup", table_name="trade_remedies")
    op.drop_table("trade_remedies")
