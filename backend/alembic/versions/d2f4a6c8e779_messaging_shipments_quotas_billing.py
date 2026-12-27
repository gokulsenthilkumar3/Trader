"""messages, shipments, monthly imports, tariff quotas, subscriptions, API key hashes, schedules and webhook retries

Revision ID: d2f4a6c8e779
Revises: c1e3a5b7d668
"""
import sqlalchemy as sa
from alembic import op

revision = "d2f4a6c8e779"
down_revision = "c1e3a5b7d668"
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    # Loader scripts and older app versions create missing tables on start, so some may already be here (with their indexes).
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    op.add_column("integration_settings", sa.Column("key_hash", sa.String(64), nullable=True))
    op.add_column("integration_settings", _ts("next_run_at", True))
    op.add_column("integration_settings", sa.Column("last_result", sa.String(200), nullable=False, server_default=""))
    op.create_index("ix_integration_settings_key_hash", "integration_settings", ["key_hash"])
    op.add_column("webhook_deliveries", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("webhook_deliveries", _ts("next_attempt_at", True))
    op.create_index("ix_webhook_deliveries_next_attempt_at", "webhook_deliveries", ["next_attempt_at"])
    if "message_threads" not in existing:
        op.create_table(
            "message_threads",
            sa.Column("id", sa.String(48), primary_key=True),
            sa.Column("context_type", sa.String(8), nullable=False),
            sa.Column("context_id", sa.String(48), nullable=False),
            sa.Column("buyer_company_id", sa.String(48), sa.ForeignKey("companies.id"), nullable=False),
            sa.Column("supplier_company_id", sa.String(48), sa.ForeignKey("companies.id"), nullable=False),
            _ts("created_at"), _ts("last_message_at"), _ts("buyer_read_at", True), _ts("supplier_read_at", True),
            sa.UniqueConstraint("context_type", "context_id", "supplier_company_id", name="uq_message_thread"),
        )
        for col in ("context_id", "buyer_company_id", "supplier_company_id", "last_message_at"):
            op.create_index(f"ix_message_threads_{col}", "message_threads", [col])
    if "messages" not in existing:
        op.create_table(
            "messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("thread_id", sa.String(48), sa.ForeignKey("message_threads.id"), nullable=False),
            sa.Column("sender_org_id", sa.String(48), nullable=False),
            sa.Column("sender_user_id", sa.String(64), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            _ts("created_at"),
        )
        op.create_index("ix_messages_thread_id", "messages", ["thread_id"])
        op.create_index("ix_messages_sender_org_id", "messages", ["sender_org_id"])
    if "shipments" not in existing:
        op.create_table(
            "shipments",
            sa.Column("order_id", sa.String(48), sa.ForeignKey("trade_orders.id"), primary_key=True),
            sa.Column("carrier", sa.String(80), nullable=False),
            sa.Column("tracking_number", sa.String(80), nullable=False),
            sa.Column("mode", sa.String(8), nullable=False),
            sa.Column("origin_port", sa.String(80), nullable=False),
            sa.Column("destination_port", sa.String(80), nullable=False),
            sa.Column("eta", sa.String(10), nullable=False),
            _ts("updated_at"),
        )
    if "shipment_events" not in existing:
        op.create_table(
            "shipment_events",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.String(48), sa.ForeignKey("trade_orders.id"), nullable=False),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("location", sa.String(120), nullable=False),
            sa.Column("note", sa.String(300), nullable=False),
            sa.Column("occurred_on", sa.String(10), nullable=False),
            sa.Column("recorded_by_org_id", sa.String(48), nullable=False),
            _ts("created_at"),
        )
        op.create_index("ix_shipment_events_order_id", "shipment_events", ["order_id"])
    if "monthly_imports" not in existing:
        op.create_table(
            "monthly_imports",
            sa.Column("reporter_iso2", sa.String(2), primary_key=True),
            sa.Column("hs_code", sa.String(6), primary_key=True),
            sa.Column("period", sa.String(6), primary_key=True),
            sa.Column("value_usd", sa.Float(), nullable=False),
        )
    if "tariff_quotas" not in existing:
        op.create_table(
            "tariff_quotas",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("importer_area", sa.String(8), nullable=False),
            sa.Column("origin_iso2", sa.String(2), nullable=False),
            sa.Column("hs_code", sa.String(6), nullable=False),
            sa.Column("order_number", sa.String(12), nullable=False),
            sa.Column("in_quota_duty", sa.String(120), nullable=False),
            sa.Column("source_id", sa.String(64), nullable=False),
        )
        op.create_index("ix_quota_lookup", "tariff_quotas", ["importer_area", "origin_iso2", "hs_code"])
    if "org_subscriptions" not in existing:
        op.create_table(
            "org_subscriptions",
            sa.Column("org_id", sa.String(48), sa.ForeignKey("companies.id"), primary_key=True),
            sa.Column("plan", sa.String(24), nullable=False),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("stripe_customer_id", sa.String(64), nullable=False),
            sa.Column("stripe_subscription_id", sa.String(64), nullable=False),
            _ts("current_period_end", True),
            sa.Column("last_event_at", sa.Integer(), nullable=False),
        )


def downgrade() -> None:
    for table in ("org_subscriptions", "tariff_quotas", "monthly_imports", "shipment_events", "shipments", "messages", "message_threads"):
        op.drop_table(table)
    op.drop_index("ix_webhook_deliveries_next_attempt_at", table_name="webhook_deliveries")
    op.drop_column("webhook_deliveries", "next_attempt_at")
    op.drop_column("webhook_deliveries", "attempts")
    op.drop_index("ix_integration_settings_key_hash", table_name="integration_settings")
    for col in ("last_result", "next_run_at", "key_hash"):
        op.drop_column("integration_settings", col)
