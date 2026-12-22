"""composite indexes for hs/flow/period lookups

Revision ID: c3a5e7f9b002
Revises: b7c1d9e4a001
"""
from alembic import op

revision = "c3a5e7f9b002"
down_revision = "b7c1d9e4a001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_trade_obs_hs_flow_period", "trade_observations", ["hs_code", "flow", "period", "is_active"])
    op.create_index("ix_trade_obs_reporter_hs_flow", "trade_observations", ["reporter_iso2", "hs_code", "flow", "period"])


def downgrade() -> None:
    op.drop_index("ix_trade_obs_reporter_hs_flow", "trade_observations")
    op.drop_index("ix_trade_obs_hs_flow_period", "trade_observations")
