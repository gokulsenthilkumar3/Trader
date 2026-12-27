"""Email digests that run on a customer's cron schedule."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.security import send_email
from app.db.models import IntegrationSetting, OrganizationUser
from app.schemas.trade import OpportunitySearchRequest
from app.services.cron import next_run
from app.services.export_service import generate_csv_bytes
from app.services.opportunity_engine import find_export_opportunities

logger = logging.getLogger("tradebridge.reports")


def member_email(db: Session, org_id: str, email: str) -> bool:
    """Digests only go to active people in the organization, so the platform cannot be used to mail strangers."""
    return (
        db.query(OrganizationUser.id)
        .filter(OrganizationUser.org_id == org_id, OrganizationUser.email == email.strip().lower(), OrganizationUser.is_active.is_(True))
        .first() is not None
    )


def build_digest(db: Session, item: IntegrationSetting) -> tuple[str, str, bytes]:
    cfg = item.config_json or {}
    hs, origin = str(cfg.get("hs_code") or "850152"), str(cfg.get("origin") or "IN").upper()
    found = find_export_opportunities(db, OpportunitySearchRequest(origin_country=origin, hs_code=hs, page=1, pageSize=20))
    rows = [
        {"iso2": m.country_iso2, "country": m.country_name, "import_value_usd": m.import_value_usd,
         "yoy_growth_pct": m.yoy_growth_pct, "effective_duty_pct": m.effective_duty_pct,
         "priority_score": m.scores.overall_priority_score}
        for m in found.items
    ]
    top = "\n".join(
        f"{i}. {r['country']}: imports ${r['import_value_usd']:,.0f}, duty {r['effective_duty_pct']:.1f}%, score {r['priority_score']:.0f}/100"
        for i, r in enumerate(rows[:10], start=1)
    ) or "No market data is loaded for this product."
    body = f"{item.name}\n\nTop markets for HS {hs} from {origin}:\n\n{top}\n\nThe attached CSV has up to 20 markets. Figures are the latest annual data loaded in TradeBridge."
    return f"TradeBridge: {item.name}", body, generate_csv_bytes(rows)


def send_digest(db: Session, item: IntegrationSetting) -> tuple[bool, str]:
    """Send one digest now. Returns (sent, what happened)."""
    if not member_email(db, item.tenant_id, item.target):
        return False, "The recipient is not an active member of this organization."
    try:
        subject, body, csv_bytes = build_digest(db, item)
        if send_email(item.target.strip(), subject, body, attachments=[("tradebridge-markets.csv", csv_bytes)]):
            return True, "Sent"
        return False, "The email was not sent: delivery is not configured or the provider refused it."
    except Exception as exc:
        logger.exception("Digest %s failed", item.id)
        return False, f"Failed: {type(exc).__name__}"


def run_due(session_factory: Callable[[], Session]) -> dict:
    """Send every digest whose time has come. The next run is claimed first, so overlapping processes send one copy."""
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        for item in db.query(IntegrationSetting).filter(  # schedules saved before digests existed
                IntegrationSetting.kind == "scheduled_report", IntegrationSetting.enabled.is_(True),
                IntegrationSetting.next_run_at.is_(None), IntegrationSetting.last_result == ""):
            try:
                item.next_run_at = next_run(item.schedule_cron, now)
            except ValueError as exc:
                item.last_result = f"Invalid schedule: {exc}"[:200]
        db.commit()
        due = [r.id for r in db.query(IntegrationSetting.id).filter(
            IntegrationSetting.kind == "scheduled_report", IntegrationSetting.enabled.is_(True),
            IntegrationSetting.next_run_at.is_not(None), IntegrationSetting.next_run_at <= now)]
    sent = failed = 0
    for item_id in due:
        try:
            with session_factory() as db:
                item = db.get(IntegrationSetting, item_id)
                if item is None or item.next_run_at is None:
                    continue
                claimed = (
                    db.query(IntegrationSetting)
                    .filter(IntegrationSetting.id == item_id, IntegrationSetting.next_run_at == item.next_run_at)
                    .update({"next_run_at": next_run(item.schedule_cron, now), "last_triggered_at": now}, synchronize_session=False)
                )
                db.commit()
                if not claimed:
                    continue
                db.refresh(item)
                ok, note = send_digest(db, item)
                item.last_result = note[:200]
                db.commit()
                sent += ok
                failed += not ok
        except Exception:
            failed += 1
            logger.exception("Could not run digest %s", item_id)
    return {"due": len(due), "sent": sent, "failed": failed}
