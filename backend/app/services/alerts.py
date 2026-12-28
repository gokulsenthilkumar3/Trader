"""Evaluate user alert rules against current data and deliver the ones that newly trigger."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.security import send_email
from app.db.models import AlertRule, OrganizationUser, TradeObservation
from app.services.landed_cost import resolve_effective_tariff_with_meta
from app.services.notifications import notify
from app.services.restrictions import get_restriction

logger = logging.getLogger("tradebridge.alerts")

KINDS = {
    "tariff_below": "Duty on HS {hs} {origin}→{dest} falls below {thr}%",
    "tariff_above": "Duty on HS {hs} {origin}→{dest} rises above {thr}%",
    "market_import_above": "{dest} annual imports of HS {hs} exceed ${thr:,.0f}",
    "restriction_change": "Trade-restriction status of {dest} changes",
}


def describe(rule: AlertRule) -> str:
    return KINDS.get(rule.kind, rule.kind).format(
        hs=rule.hs_code, origin=rule.origin_iso2, dest=rule.destination_iso2, thr=rule.threshold or 0
    )


def evaluate(db: Session, rule: AlertRule) -> dict:
    """Return {triggered, value, detail}. value is the number the user is watching (None when no data)."""
    dest = rule.destination_iso2
    if rule.kind in ("tariff_below", "tariff_above"):
        _mfn, effective, *_ = resolve_effective_tariff_with_meta(db, rule.origin_iso2 or "", dest, rule.hs_code or "", True)
        trig = effective < rule.threshold if rule.kind == "tariff_below" else effective > rule.threshold
        return {"triggered": bool(trig), "value": round(effective, 2), "detail": f"Current effective duty {effective:.2f}%"}
    if rule.kind == "market_import_above":
        period = (
            db.query(func.max(TradeObservation.period))
            .filter(TradeObservation.reporter_iso2 == dest, TradeObservation.hs_code == rule.hs_code,
                    TradeObservation.flow == "IMPORT", TradeObservation.is_active.is_(True))
            .scalar()
        )
        if not period:
            return {"triggered": False, "value": None, "detail": "No import data for this market and product"}
        value = (
            db.query(func.max(TradeObservation.trade_value_usd))
            .filter(TradeObservation.reporter_iso2 == dest, TradeObservation.hs_code == rule.hs_code,
                    TradeObservation.flow == "IMPORT", TradeObservation.period == period,
                    TradeObservation.is_active.is_(True))
            .scalar()
        ) or 0.0
        return {"triggered": value > (rule.threshold or 0), "value": round(value, 0), "detail": f"{period} imports ${value:,.0f}"}
    if rule.kind == "restriction_change":
        r = get_restriction(dest)
        level = r.level if r else "none"
        baseline = (rule.last_state or {}).get("baseline", level)  # first evaluation records the baseline
        return {"triggered": level != baseline, "value": level, "baseline": baseline, "detail": f"Restriction level: {level}"}
    return {"triggered": False, "value": None, "detail": "Unknown alert type"}


def _next_state(db: Session, rule: AlertRule, now: datetime) -> tuple[dict, bool]:
    """Evaluate a rule; return its new state and whether it just flipped to triggered."""
    result = evaluate(db, rule)
    prev = rule.last_state or {}
    state = {
        "triggered": result["triggered"], "value": result["value"], "detail": result["detail"],
        "baseline": result.get("baseline", prev.get("baseline")),
        "checked_at": now.isoformat(),
    }
    return state, bool(result["triggered"] and not prev.get("triggered"))


def initialize(db: Session, rule: AlertRule) -> None:
    """Record the baseline and current value of a new rule. The caller commits; nothing is sent."""
    now = datetime.now(timezone.utc)
    rule.last_state, _newly = _next_state(db, rule, now)
    rule.checked_at = now


def check_rule(db: Session, rule: AlertRule) -> bool:
    """Re-check one rule and deliver its alert if it just triggered. Returns True when it did.

    The update only applies if nobody else checked the rule since we read it, so when the sweep, another API
    process and a user's own request overlap, exactly one of them delivers the alert.
    """
    seen = rule.checked_at
    now = datetime.now(timezone.utc)
    state, newly = _next_state(db, rule, now)
    claimed = (
        db.query(AlertRule)
        .filter(AlertRule.id == rule.id, AlertRule.checked_at.is_(None) if seen is None else AlertRule.checked_at == seen)
        .update({"last_state": state, "checked_at": now}, synchronize_session=False)
    )
    if not claimed:
        db.rollback()
        return False
    if not newly:
        db.commit()
        return False

    mail = None
    if rule.channel == "email":
        owner = db.query(OrganizationUser).filter(OrganizationUser.id == rule.user_id).first()
        if owner and owner.is_active:
            mail = (owner.email, f"TradeBridge alert: {rule.name}", f"{describe(rule)}\n\n{state['detail']}")
    rule_id = rule.id
    notify(db, rule.tenant_id, "alert", f"Alert triggered: {rule.name}", state["detail"], "/integrations")
    db.commit()  # state and in-app notice together, and before mailing: a crash can lose an email but never repeat one
    if mail:
        try:
            if not send_email(*mail):
                logger.warning("Alert %s triggered but its email was not accepted; the in-app notice was saved", rule_id)
        except Exception:  # a mail outage must not stop the remaining rules
            logger.exception("Alert %s triggered but its email failed; the in-app notice was saved", rule_id)
    return True


def sweep(session_factory: Callable[[], Session], older_than: timedelta) -> dict:
    """Check every active rule, in all organizations, that was not checked within `older_than`."""
    cutoff = datetime.now(timezone.utc) - older_than
    with session_factory() as db:
        ids = [
            row.id for row in db.query(AlertRule.id)
            .filter(AlertRule.is_active.is_(True), or_(AlertRule.checked_at.is_(None), AlertRule.checked_at <= cutoff))
            .order_by(AlertRule.checked_at)
        ]
    checked = triggered = failed = 0
    for rule_id in ids:
        try:
            with session_factory() as db:  # one short session per rule: tariff lookups are memoized per session
                rule = db.get(AlertRule, rule_id)
                if rule is None or not rule.is_active:
                    continue
                triggered += check_rule(db, rule)
                checked += 1
        except Exception:
            failed += 1
            logger.exception("Could not check alert %s", rule_id)
    return {"checked": checked, "triggered": triggered, "failed": failed}
