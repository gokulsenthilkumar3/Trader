"""sanctions list entries

Revision ID: c9a1e3f5b008
Revises: b8f0d2e4a007
"""
import sqlalchemy as sa
from alembic import op

revision = "c9a1e3f5b008"
down_revision = "b8f0d2e4a007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sanctions_entries",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("source_uid", sa.String(48), nullable=False),
        sa.Column("name", sa.String(400), nullable=False),
        sa.Column("name_norm", sa.String(400), nullable=False),
        sa.Column("is_alias", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("country", sa.String(120), nullable=False, server_default=""),
        sa.Column("programs", sa.String(200), nullable=False, server_default=""),
    )
    op.create_index("ix_sanctions_entries_source", "sanctions_entries", ["source"])
    op.create_index("ix_sanctions_entries_name_norm", "sanctions_entries", ["name_norm"])


def downgrade() -> None:
    op.drop_index("ix_sanctions_entries_name_norm", table_name="sanctions_entries")
    op.drop_index("ix_sanctions_entries_source", table_name="sanctions_entries")
    op.drop_table("sanctions_entries")
