"""A transparent trade-risk score: every factor is shown, and unknown factors are named instead of being filled in."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import Company, Country, TradeOrder
from app.services.restrictions import get_restriction

PAYMENT_RISK = {"TT_ADVANCE": 8.0, "LC": 15.0, "CAD": 45.0, "OPEN_ACCOUNT": 75.0}  # seller's exposure if the buyer does not pay
LARGE_UNSECURED_USD = 50_000


def _counterparty(db: Session, comp: Company) -> tuple[float, str]:
    if comp.sanctions_status not in (None, "clear"):
        return 100.0, "Sanctions screening is not clear"
    score, notes = (20.0, ["identity verified"]) if comp.verification_status == "verified_kyb" else (70.0, ["identity not verified"])
    orders = db.query(TradeOrder.status).filter((TradeOrder.buyer_company_id == comp.id) | (TradeOrder.supplier_company_id == comp.id)).all()
    done, disputed = sum(o.status == "completed" for o in orders), sum(o.status == "disputed" for o in orders)
    score += min(40.0, 20.0 * disputed) - min(10.0, 2.0 * done)
    notes.append(f"{done} completed and {disputed} disputed orders here")
    return max(5.0, min(100.0, score)), ", ".join(notes)


def assess_risk(db: Session, company_id: str | None, destination: str, payment_method: str, value_usd: float) -> dict:
    comp = db.get(Company, company_id) if company_id else None
    country = db.get(Country, destination)
    restriction = get_restriction(destination)
    payment = PAYMENT_RISK[payment_method]
    unsecured = payment_method in ("CAD", "OPEN_ACCOUNT") and value_usd >= LARGE_UNSECURED_USD
    factors: list[dict] = [{"factor": "Payment method", "score": min(100.0, payment + (15.0 if unsecured else 0.0)), "weight": 0.4,
                            "detail": f"${value_usd:,.0f} without bank security" if unsecured else "Seller's exposure if the buyer does not pay"}]
    unknown = []
    if comp:
        score, detail = _counterparty(db, comp)
        factors.append({"factor": "Counterparty", "score": score, "weight": 0.35, "detail": detail})
    else:
        unknown.append("counterparty (no company chosen)")
    if country and "ease_of_entry_score" in (country.field_sources or {}):
        factors.append({"factor": "Customs", "score": round(100.0 - country.ease_of_entry_score, 1), "weight": 0.25,
                        "detail": "World Bank customs clearance efficiency"})
    else:
        unknown.append(f"customs efficiency in {destination}")
    composite = round(sum(f["score"] * f["weight"] for f in factors) / sum(f["weight"] for f in factors), 1)
    if restriction:
        floor = {"embargo": 100.0, "sectoral": 60.0, "targeted": 45.0}[restriction.level]
        composite = max(composite, floor)
        factors.append({"factor": "Sanctions", "score": floor, "weight": 0.0, "detail": f"{restriction.level.capitalize()}: {restriction.summary}"})
    if comp and comp.sanctions_status not in (None, "clear"):
        composite = 100.0
    band = "low" if composite < 25 else "medium" if composite < 45 else "high"
    if composite >= 100:
        advice = "Do not proceed until sanctions screening is resolved."
    elif band == "high":
        advice = "Ask for a confirmed letter of credit or an advance deposit before shipping."
    elif band == "medium":
        advice = "Use a letter of credit or export credit insurance."
    else:
        advice = "Standard terms are reasonable. Keep the shipping documents until payment is secured."
    return {"composite_risk_score": composite, "risk_band": band, "factors": factors, "not_assessed": unknown, "recommendation": advice,
            "note": "A screening aid built from the factors shown. It is not a credit rating."}
