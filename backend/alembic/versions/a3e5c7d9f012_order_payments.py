"""manual payment ledger on orders

Revision ID: a3e5c7d9f012
Revises: f2d4b6c8e011
"""
import sqlalchemy as sa
from alembic import op

revision = "a3e5c7d9f012"
down_revision = "f2d4b6c8e011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trade_orders") as b:
        b.add_column(sa.Column("payment_status", sa.String(16), nullable=False, server_default="unpaid"))
        b.add_column(sa.Column("payment_reference", sa.String(120), nullable=False, server_default=""))
        b.add_column(sa.Column("payment_declared_usd", sa.Float, nullable=False, server_default="0"))
        b.add_column(sa.Column("payment_received_usd", sa.Float, nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("trade_orders") as b:
        for c in ("payment_received_usd", "payment_declared_usd", "payment_reference", "payment_status"):
            b.drop_column(c)
