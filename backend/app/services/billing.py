"""Paid plans through Stripe. Without a Stripe key there are no plans and no limits."""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import OrgSubscription

logger = logging.getLogger("tradebridge.billing")

# What each plan allows. Prices live in Stripe only.
PLANS: dict[str, dict[str, int]] = {
    "free": {"seats": 2, "alerts": 5, "integrations": 2},
    "starter": {"seats": 5, "alerts": 20, "integrations": 5},
    "professional": {"seats": 15, "alerts": 50, "integrations": 20},
    "business": {"seats": 50, "alerts": 50, "integrations": 50},
}
_PAID_STATUSES = {"active", "trialing", "past_due"}  # past_due keeps access while Stripe retries the card


def enabled() -> bool:
    return bool(settings.stripe_secret_key)


def current_plan(db: Session, org_id: str) -> str:
    sub = db.get(OrgSubscription, org_id)
    return sub.plan if sub and sub.status in _PAID_STATUSES and sub.plan in PLANS else "free"


def assert_within(db: Session, org_id: str, resource: str, used: int) -> None:
    """Raise 402 when adding one more would pass the plan's limit. Existing items are never removed."""
    if not enabled():
        return
    plan = current_plan(db, org_id)
    limit = PLANS[plan][resource]
    if used >= limit:
        raise HTTPException(status_code=402, detail=f"Your {plan} plan includes {limit} {resource}. Upgrade under Exports & Integrations to add more.")


def _stripe(path: str, data: dict[str, str]) -> dict:
    try:
        resp = httpx.post(f"https://api.stripe.com/v1/{path}", data=data, headers={"Authorization": f"Bearer {settings.stripe_secret_key}"}, timeout=15)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The payment provider could not be reached. Please try again.") from exc
    if resp.status_code >= 400:
        logger.error("Stripe %s failed: %s %s", path, resp.status_code, resp.text[:300])
        raise HTTPException(status_code=502, detail="The payment provider refused the request. Please try again later.")
    return resp.json()


def checkout_url(db: Session, org_id: str, email: str, plan: str) -> str:
    price = settings.stripe_prices.get(plan)
    if not price or plan not in PLANS:
        raise HTTPException(status_code=422, detail=f"The '{plan}' plan is not available.")
    sub = db.get(OrgSubscription, org_id)
    if sub and sub.stripe_subscription_id and sub.status in _PAID_STATUSES:
        raise HTTPException(status_code=409, detail="You already have a subscription. Change it under Manage billing.")
    back = f"{settings.public_web_url}/integrations"
    data = {"mode": "subscription", "line_items[0][price]": price, "line_items[0][quantity]": "1", "success_url": f"{back}?billing=done",
            "cancel_url": back, "client_reference_id": org_id, "subscription_data[metadata][org_id]": org_id}
    data |= {"customer": sub.stripe_customer_id} if sub and sub.stripe_customer_id else {"customer_email": email}
    return _stripe("checkout/sessions", data)["url"]


def portal_url(db: Session, org_id: str) -> str:
    sub = db.get(OrgSubscription, org_id)
    if not sub or not sub.stripe_customer_id:
        raise HTTPException(status_code=409, detail="There is no subscription to manage yet.")
    return _stripe("billing_portal/sessions", {"customer": sub.stripe_customer_id, "return_url": f"{settings.public_web_url}/integrations"})["url"]


def verify_signature(payload: bytes, header: str, now: float | None = None) -> None:
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((v for k, v in parts if k.strip() == "t"), "")
    good = hmac.new(settings.stripe_webhook_secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    if not stamp.isdigit() or abs((now or time.time()) - int(stamp)) > 300 or not any(
            k.strip() == "v1" and hmac.compare_digest(v.encode(), good.encode()) for k, v in parts):
        raise HTTPException(status_code=400, detail="Invalid signature.")


def apply_event(db: Session, event: dict) -> bool:
    """Update the plan from a subscription event. Returns False when the event changes nothing."""
    if event.get("type") not in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        return False
    obj = event["data"]["object"]
    org_id = (obj.get("metadata") or {}).get("org_id")
    item = ((obj.get("items") or {}).get("data") or [{}])[0]
    plan = next((p for p, price in settings.stripe_prices.items() if price == (item.get("price") or {}).get("id")), None)
    deleted = event["type"].endswith("deleted")
    sub = db.get(OrgSubscription, org_id) if org_id else None
    same = sub is not None and sub.stripe_subscription_id == obj["id"]
    if org_id and not plan:
        logger.error("Stripe event %s has a price that is not in TRADEBRIDGE_STRIPE_PRICES", event.get("id"))
        plan = sub.plan if same else None  # an old price id: keep the plan, but still follow its status, above all a cancellation
    if not org_id or not plan:
        logger.error("Stripe event %s has no known organization or plan", event.get("id"))
        return False
    if sub is None:
        sub = OrgSubscription(org_id=org_id, last_event_at=0)
        db.add(sub)
    if int(event.get("created", 0)) < (sub.last_event_at or 0):
        return False  # Stripe does not guarantee order
    status = "canceled" if deleted else str(obj.get("status", ""))
    if sub.stripe_subscription_id and not same and status not in _PAID_STATUSES:
        return False  # another subscription ended or was never paid; the current one is unaffected
    ends = obj.get("current_period_end") or item.get("current_period_end")
    sub.plan, sub.status = plan, status
    sub.stripe_customer_id, sub.stripe_subscription_id = str(obj.get("customer") or ""), obj["id"]
    sub.current_period_end = datetime.fromtimestamp(ends, timezone.utc) if ends else None
    sub.last_event_at = int(event.get("created", 0))
    db.commit()
    return True
