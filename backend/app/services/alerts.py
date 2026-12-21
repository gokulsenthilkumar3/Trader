"""Evaluate user alert rules against current data. Pure reads; notification is the caller's job."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import AlertRule, TradeObservation
from app.services.landed_cost import resolve_effective_tariff_with_meta
from app.services.restrictions import get_restriction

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


def refresh(db: Session, rule: AlertRule) -> tuple[dict, bool]:
    """Evaluate, persist state, and report whether it just flipped to triggered (for notifications)."""
    result = evaluate(db, rule)
    prev = rule.last_state or {}
    newly = bool(result["triggered"] and not prev.get("triggered"))
    rule.last_state = {
        "triggered": result["triggered"], "value": result["value"], "detail": result["detail"],
        "baseline": result.get("baseline", prev.get("baseline")),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    return result, newly
