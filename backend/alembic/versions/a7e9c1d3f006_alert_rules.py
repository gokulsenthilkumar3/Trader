"""user-defined alert rules

Revision ID: a7e9c1d3f006
Revises: f6d8b0c2e005
"""
import sqlalchemy as sa
from alembic import op

revision = "a7e9c1d3f006"
down_revision = "f6d8b0c2e005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("tenant_id", sa.String(48), nullable=False),
        sa.Column("user_id", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("hs_code", sa.String(6)),
        sa.Column("origin_iso2", sa.String(2)),
        sa.Column("destination_iso2", sa.String(2), nullable=False),
        sa.Column("threshold", sa.Float()),
        sa.Column("channel", sa.String(16), server_default="in_app"),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true()),
        sa.Column("last_state", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_alert_rules_tenant_id", "alert_rules", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_alert_rules_tenant_id", "alert_rules")
    op.drop_table("alert_rules")
