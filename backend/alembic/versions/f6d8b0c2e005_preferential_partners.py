"""importer -> partner preferential relationships observed in WITS

Revision ID: f6d8b0c2e005
Revises: e5c7a9b1d004
"""
import sqlalchemy as sa
from alembic import op

revision = "f6d8b0c2e005"
down_revision = "e5c7a9b1d004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "preferential_partners",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("importer_iso2", sa.String(2), nullable=False),
        sa.Column("partner_iso2", sa.String(2), nullable=False),
        sa.Column("sample_products_with_preference", sa.Integer(), server_default="0"),
        sa.Column("sample_size", sa.Integer(), server_default="0"),
        sa.Column("year", sa.Integer()),
        sa.Column("source_id", sa.String(64), server_default="WITS_TRAINS"),
        sa.Column("retrieved_at", sa.String(32), server_default=""),
    )
    op.create_index("ix_pref_partner", "preferential_partners", ["importer_iso2", "partner_iso2"])


def downgrade() -> None:
    op.drop_index("ix_pref_partner", "preferential_partners")
    op.drop_table("preferential_partners")
