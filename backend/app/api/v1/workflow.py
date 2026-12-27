"""Messaging, shipments, trade documents, registry checks, origin rules, seasonality and billing."""
from datetime import date, datetime, timedelta, timezone
import json
import re
from typing import Literal
from urllib.parse import quote
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import ActorContext, assert_org_access, get_actor_context, write_audit_log
from app.db.database import SessionLocal, get_db
from app.db.models import (
    Company,
    DocumentVault,
    HSCode,
    Message,
    MessageThread,
    OrganizationUser,
    Quotation,
    RFQ,
    Shipment,
    ShipmentEvent,
    TradeOrder,
)
from app.schemas.trade import HSCodeStr
from app.services import billing, origin_rules, registry_check, seasonality
from app.services.export_service import generate_pdf_bytes
from app.services.notifications import notify
from app.services.storage_service import save_document_bytes, validate_upload_file

router = APIRouter()
MESSAGES_PER_MINUTE = 20


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


# ---------------------------------------------------------------- messages


class ThreadCreateRequest(BaseModel):
    context_type: Literal["rfq", "order"]
    context_id: str = Field(..., min_length=1, max_length=48)
    supplier_company_id: str | None = Field(default=None, max_length=48, description="Needed when a buyer writes about an RFQ")
    body: str = Field(..., min_length=1, max_length=4000)


class MessageCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)


def _side(thread: MessageThread, actor: ActorContext) -> str:
    """Only the two companies can read a conversation; reviewers cannot either."""
    if actor.org_id == thread.buyer_company_id:
        return "buyer"
    if actor.org_id == thread.supplier_company_id:
        return "supplier"
    raise HTTPException(status_code=404, detail="Conversation not found")


def _thread(db: Session, thread_id: str, actor: ActorContext) -> tuple[MessageThread, str]:
    thread = db.get(MessageThread, thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return thread, _side(thread, actor)


def _unread(db: Session, thread: MessageThread, side: str) -> int:
    seen = thread.buyer_read_at if side == "buyer" else thread.supplier_read_at
    own = thread.buyer_company_id if side == "buyer" else thread.supplier_company_id
    q = db.query(Message.id).filter(Message.thread_id == thread.id, Message.sender_org_id != own)
    return (q.filter(Message.created_at > seen) if seen else q).count()


def _post_message(db: Session, thread: MessageThread, side: str, actor: ActorContext, body: str) -> None:
    from app.api.v1.routes import require_verified_org

    body = body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Write a message first.")
    sender = db.get(Company, actor.org_id)
    require_verified_org(sender, actor, "send messages")
    now = datetime.now(timezone.utc)
    recent = db.query(Message.id).filter(Message.sender_org_id == actor.org_id, Message.created_at > now - timedelta(minutes=1)).count()
    if recent >= MESSAGES_PER_MINUTE:
        raise HTTPException(status_code=429, detail="You are sending messages too quickly. Please wait a minute.")
    other_side = "supplier" if side == "buyer" else "buyer"
    first_unread = _unread(db, thread, other_side) == 0
    db.add(Message(thread_id=thread.id, sender_org_id=actor.org_id, sender_user_id=actor.user_id, body=body, created_at=now))
    thread.last_message_at = now
    setattr(thread, f"{side}_read_at", now)
    if first_unread:  # one notice per unread batch, not one per message
        other = thread.supplier_company_id if side == "buyer" else thread.buyer_company_id
        notify(db, other, "message_received", f"New message from {sender.name}", body[:200], f"/?tab=messages&thread={thread.id}")


@router.get("/messages/threads", tags=["Messaging"])
def list_threads(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    threads = (db.query(MessageThread)
               .filter(or_(MessageThread.buyer_company_id == actor.org_id, MessageThread.supplier_company_id == actor.org_id))
               .order_by(MessageThread.last_message_at.desc()).limit(100).all())
    ids = {t.buyer_company_id for t in threads} | {t.supplier_company_id for t in threads}
    names = dict(db.query(Company.id, Company.name).filter(Company.id.in_(ids)).all())
    titles = dict(db.query(RFQ.id, RFQ.title).filter(RFQ.id.in_([t.context_id for t in threads if t.context_type == "rfq"])).all())
    out = []
    for t in threads:
        side = _side(t, actor)
        other = t.supplier_company_id if side == "buyer" else t.buyer_company_id
        last = db.query(Message.body).filter(Message.thread_id == t.id).order_by(Message.id.desc()).first()
        out.append({"id": t.id, "context_type": t.context_type, "context_id": t.context_id,
                    "subject": titles.get(t.context_id, f"Order {t.context_id}"), "counterparty_id": other, "counterparty_name": names.get(other, other),
                    "last_message": last.body[:140] if last else "", "last_message_at": _aware(t.last_message_at).isoformat(), "unread": _unread(db, t, side)})
    return out


@router.post("/messages/threads", tags=["Messaging"])
def open_thread(req: ThreadCreateRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Start (or continue) the conversation about an RFQ or an order."""
    from app.api.v1.routes import assert_no_demo_mix

    if req.context_type == "order":
        order = db.get(TradeOrder, req.context_id)
        if not order or actor.org_id not in {order.buyer_company_id, order.supplier_company_id}:
            raise HTTPException(status_code=404, detail="Order not found")
        buyer_id, supplier_id = order.buyer_company_id, order.supplier_company_id
    else:
        rfq = db.get(RFQ, req.context_id)
        if not rfq:
            raise HTTPException(status_code=404, detail="RFQ not found")
        buyer_id = rfq.buyer_company_id
        if actor.org_id == buyer_id:
            supplier_id = req.supplier_company_id or ""
            if not db.query(Quotation.id).filter(Quotation.rfq_id == rfq.id, Quotation.supplier_company_id == supplier_id).first():
                raise HTTPException(status_code=422, detail="Choose a supplier that has quoted on this RFQ.")
        else:
            supplier_id = actor.org_id
            quoted = db.query(Quotation.id).filter(Quotation.rfq_id == rfq.id, Quotation.supplier_company_id == supplier_id).first()
            if rfq.status != "open" and not quoted:
                raise HTTPException(status_code=409, detail="This RFQ is closed.")
    supplier = db.get(Company, supplier_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Company not found")
    assert_no_demo_mix(db.get(Company, buyer_id), supplier)
    thread = (db.query(MessageThread)
              .filter(MessageThread.context_type == req.context_type, MessageThread.context_id == req.context_id,
                      MessageThread.supplier_company_id == supplier_id).first())
    if not thread:
        thread = MessageThread(id=f"thr_{uuid.uuid4().hex[:10]}", context_type=req.context_type, context_id=req.context_id,
                               buyer_company_id=buyer_id, supplier_company_id=supplier_id)
        db.add(thread)
        db.flush()
    _post_message(db, thread, _side(thread, actor), actor, req.body)
    db.commit()
    return {"id": thread.id}


@router.get("/messages/threads/{thread_id}", tags=["Messaging"])
def read_thread(thread_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    thread, side = _thread(db, thread_id, actor)
    rows = db.query(Message).filter(Message.thread_id == thread.id).order_by(Message.id.desc()).limit(200).all()[::-1]
    if actor.auth_method != "api_key":  # a read-only integration must not mark messages as seen by a person
        setattr(thread, f"{side}_read_at", datetime.now(timezone.utc))
        db.commit()
    users = dict(db.query(OrganizationUser.id, OrganizationUser.full_name).filter(OrganizationUser.id.in_({m.sender_user_id for m in rows})).all())
    return {"id": thread.id, "messages": [
        {"id": m.id, "mine": m.sender_org_id == actor.org_id, "sender_name": users.get(m.sender_user_id, ""), "body": m.body,
         "created_at": _aware(m.created_at).isoformat()} for m in rows]}


@router.post("/messages/threads/{thread_id}", tags=["Messaging"])
def reply(thread_id: str, req: MessageCreateRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    thread, side = _thread(db, thread_id, actor)
    _post_message(db, thread, side, actor, req.body)
    db.commit()
    return {"id": thread.id}


# ---------------------------------------------------------------- shipments and documents

SHIPMENT_STATUSES = ("booked", "picked_up", "departed", "transshipment", "arrived", "customs_hold", "customs_cleared", "out_for_delivery", "delivered")
TRACKING_LINKS = {
    "maersk": "https://www.maersk.com/tracking/{}",
    "dhl": "https://www.dhl.com/global-en/home/tracking.html?tracking-id={}",
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={}",
    "ups": "https://www.ups.com/track?tracknum={}",
}


def _iso_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError("Use a date like 2026-12-31") from exc


class ShipmentRequest(BaseModel):
    carrier: str = Field(..., min_length=2, max_length=80)
    tracking_number: str = Field(default="", max_length=80)
    mode: Literal["SEA", "AIR", "ROAD", "RAIL"] = "SEA"
    origin_port: str = Field(default="", max_length=80)
    destination_port: str = Field(default="", max_length=80)
    eta: str = ""

    @field_validator("eta")
    @classmethod
    def _eta(cls, v: str) -> str:
        return _iso_date(v) if v else ""


class ShipmentEventRequest(BaseModel):
    status: Literal[SHIPMENT_STATUSES]  # type: ignore[valid-type]
    occurred_on: str
    location: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=300)

    @field_validator("occurred_on")
    @classmethod
    def _when(cls, v: str) -> str:
        v = _iso_date(v)
        if v > (date.today() + timedelta(days=1)).isoformat():  # a day of slack for time zones ahead of the server
            raise ValueError("This date is in the future")
        return v


class GenerateDocumentRequest(BaseModel):
    kind: Literal["commercial_invoice", "packing_list"]
    net_weight_kg: float | None = Field(default=None, gt=0, le=1e9)
    gross_weight_kg: float | None = Field(default=None, gt=0, le=1e9)
    packages: int | None = Field(default=None, ge=1, le=1_000_000)


def _order(db: Session, order_id: str, actor: ActorContext) -> TradeOrder:
    order = db.get(TradeOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    assert_org_access(actor, {order.buyer_company_id, order.supplier_company_id}, "access another organization's order")
    return order


def _supplier_order(db: Session, order_id: str, actor: ActorContext, action: str) -> TradeOrder:
    order = _order(db, order_id, actor)
    if actor.role != "admin" and actor.org_id != order.supplier_company_id:
        raise HTTPException(status_code=403, detail=f"Only the supplier can {action}.")
    if order.status in ("cancelled", "disputed"):
        raise HTTPException(status_code=409, detail=f"This order is {order.status}.")
    return order


def _shipment_payload(db: Session, order_id: str) -> dict:
    s = db.get(Shipment, order_id)
    if not s:
        return {"order_id": order_id, "shipment": None, "events": []}
    link = next((url.format(quote(s.tracking_number, safe="")) for k, url in TRACKING_LINKS.items() if k in s.carrier.lower()), None) if s.tracking_number else None
    events = db.query(ShipmentEvent).filter(ShipmentEvent.order_id == order_id).order_by(ShipmentEvent.occurred_on.desc(), ShipmentEvent.id.desc()).all()
    return {"order_id": order_id,
            "shipment": {"carrier": s.carrier, "tracking_number": s.tracking_number, "tracking_url": link, "mode": s.mode, "origin_port": s.origin_port,
                         "destination_port": s.destination_port, "eta": s.eta, "updated_at": _aware(s.updated_at).isoformat()},
            "events": [{"id": e.id, "status": e.status, "location": e.location, "note": e.note, "occurred_on": e.occurred_on} for e in events]}


@router.get("/orders/{order_id}/shipment", tags=["Trade Execution"])
def get_shipment(order_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    _order(db, order_id, actor)
    return _shipment_payload(db, order_id)


@router.put("/orders/{order_id}/shipment", tags=["Trade Execution"])
def save_shipment(order_id: str, req: ShipmentRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    order = _supplier_order(db, order_id, actor, "record shipping details")
    s = db.get(Shipment, order_id)
    old_eta, is_new = (s.eta if s else ""), s is None
    if is_new:
        s = Shipment(order_id=order_id)
        db.add(s)
    for field, value in req.model_dump().items():
        setattr(s, field, value.strip())
    s.updated_at = datetime.now(timezone.utc)
    write_audit_log(db, actor, "SAVE_SHIPMENT", "trade_order", order_id, {"carrier": s.carrier, "eta": s.eta})
    if is_new or old_eta != s.eta:
        notify(db, order.buyer_company_id, "shipment_updated", f"Shipping details for order {order_id}",
               f"{s.carrier}{f', expected {s.eta}' if s.eta else ''}", "/?tab=orders")
    db.commit()
    return _shipment_payload(db, order_id)


@router.post("/orders/{order_id}/shipment/events", tags=["Trade Execution"])
def add_shipment_event(order_id: str, req: ShipmentEventRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    order = _supplier_order(db, order_id, actor, "record shipping updates")
    if not db.get(Shipment, order_id):
        raise HTTPException(status_code=409, detail="Add the carrier first.")
    db.add(ShipmentEvent(order_id=order_id, status=req.status, location=req.location.strip(), note=req.note.strip(),
                         occurred_on=req.occurred_on, recorded_by_org_id=actor.org_id))
    write_audit_log(db, actor, "ADD_SHIPMENT_EVENT", "trade_order", order_id, {"status": req.status, "on": req.occurred_on})
    notify(db, order.buyer_company_id, "shipment_updated", f"Order {order_id}: {req.status.replace('_', ' ')}", req.location.strip(), "/?tab=orders")
    db.commit()
    return _shipment_payload(db, order_id)


@router.post("/orders/{order_id}/documents/generate", tags=["Trade Execution"])
def generate_order_document(order_id: str, req: GenerateDocumentRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Draft a commercial invoice or packing list from the order and file it in the document vault."""
    order = _supplier_order(db, order_id, actor, "generate shipping documents")
    if req.kind == "packing_list" and not (req.net_weight_kg and req.gross_weight_kg and req.packages):
        raise HTTPException(status_code=422, detail="A packing list needs the net weight, gross weight and number of packages.")
    if req.net_weight_kg and req.gross_weight_kg and req.gross_weight_kg < req.net_weight_kg:
        raise HTTPException(status_code=422, detail="Gross weight cannot be less than net weight.")
    seller, buyer, hs = db.get(Company, order.supplier_company_id), db.get(Company, order.buyer_company_id), db.get(HSCode, order.hs_code)
    title = "COMMERCIAL INVOICE" if req.kind == "commercial_invoice" else "PACKING LIST"
    facts = [f"Number: {order.id}-{'CI' if req.kind == 'commercial_invoice' else 'PL'}", f"Date: {date.today().isoformat()}",
             f"Seller: {seller.name}, {seller.country_iso2}", f"Buyer: {buyer.name}, {buyer.country_iso2}",
             f"Destination: {order.destination_iso2}", f"Goods: HS {order.hs_code} {(hs.title if hs else '')[:80]}"]
    if req.kind == "commercial_invoice":
        facts += [f"Incoterm: {order.incoterm}", f"Payment terms: {order.payment_terms}", "Currency: USD"]
        rows = [{"hs_code": order.hs_code, "quantity": order.quantity, "unit_price": f"{order.agreed_unit_price_usd:,.2f}", "total_usd": f"{order.total_contract_value_usd:,.2f}"}]
    else:
        rows = [{"hs_code": order.hs_code, "quantity": order.quantity, "packages": req.packages, "net_kg": f"{req.net_weight_kg:,.1f}", "gross_kg": f"{req.gross_weight_kg:,.1f}"}]
    pdf = generate_pdf_bytes(title, "Draft from TradeBridge order data. Check every field, add addresses and sign before use.", facts, rows)
    name, ctype, digest = validate_upload_file(f"{req.kind}-{order.id}.pdf", "application/pdf", pdf)
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    backend, key = save_document_bytes(actor.org_id, doc_id, name, pdf)
    db.add(DocumentVault(id=doc_id, tenant_id=actor.org_id, resource_type="order", resource_id=order.id, doc_category=req.kind, filename=name,
                         content_type=ctype, size_bytes=len(pdf), sha256_hex=digest, storage_backend=backend, storage_key=key, uploaded_by_user_id=actor.user_id))
    write_audit_log(db, actor, "GENERATE_DOCUMENT", "document", doc_id, {"order_id": order.id, "kind": req.kind})
    db.commit()
    return {"id": doc_id, "filename": name}


# ---------------------------------------------------------------- company registers


class RegistryCheckRequest(BaseModel):
    lei: str = ""
    vat_number: str = ""


@router.post("/companies/{company_id}/kyb/registry", tags=["Buyer & Seller"])
def run_registry_check(company_id: str, req: RegistryCheckRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Compare a company with GLEIF (LEI) or EU VIES (VAT). Evidence for the reviewer; it never verifies anyone by itself."""
    comp = db.get(Company, company_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    if actor.role != "admin" and actor.org_id != comp.id:
        raise HTTPException(status_code=403, detail="Only your own organization can be checked.")
    lei = re.sub(r"[^A-Za-z0-9]", "", req.lei).upper()
    vat = re.sub(r"[^A-Za-z0-9]", "", req.vat_number).upper()
    if not lei and not vat:
        raise HTTPException(status_code=422, detail="Enter an LEI or an EU VAT number.")
    if lei and not registry_check.valid_lei(lei):
        raise HTTPException(status_code=422, detail="That is not a valid LEI: it has 20 characters and check digits.")
    if vat and (vat[:2] not in registry_check.EU_VAT_PREFIXES or not 4 <= len(vat) <= 14):
        raise HTTPException(status_code=422, detail="Enter an EU VAT number with its country prefix, for example IE1234567X.")
    if not settings.enable_live_external_fetch:
        raise HTTPException(status_code=503, detail="Register lookups are turned off on this server.")
    results = dict(comp.registry_refs or {})
    try:
        if lei:
            results["lei_check"] = registry_check.check_lei(lei, comp.name, comp.country_iso2)
        if vat:
            results["vat_check"] = registry_check.check_vat(vat, comp.name, comp.country_iso2)
    except registry_check.RegistryUnavailable as exc:
        raise HTTPException(status_code=503, detail="The register is not answering right now. Please try again later.") from exc
    comp.registry_refs = results
    write_audit_log(db, actor, "REGISTRY_CHECK", "company", comp.id, {k: v["matches"] for k, v in results.items() if k.endswith("_check") and isinstance(v, dict)})
    db.commit()
    return {k: v for k, v in results.items() if k in ("lei_check", "vat_check")}


# ---------------------------------------------------------------- origin rules and seasonality


class OriginMaterial(BaseModel):
    hs_code: HSCodeStr
    value_usd: float = Field(..., gt=0, le=1e10)


class OriginCheckRequest(BaseModel):
    hs_code: HSCodeStr
    fob_value_usd: float = Field(..., gt=0, le=1e10)
    non_originating: list[OriginMaterial] = Field(default_factory=list, max_length=50)
    min_value_content_pct: float | None = Field(default=None, ge=0, le=100)
    tariff_shift: Literal["chapter", "heading", "subheading"] | None = None
    tolerance_pct: float = Field(default=0, ge=0, le=100)


@router.post("/origin/check", tags=["FTA & Tariffs"])
def check_origin(req: OriginCheckRequest):
    if sum(m.value_usd for m in req.non_originating) > req.fob_value_usd:
        raise HTTPException(status_code=422, detail="Non-originating materials cannot be worth more than the finished product.")
    return origin_rules.assess(req.fob_value_usd, [m.model_dump() for m in req.non_originating], req.hs_code,
                               req.min_value_content_pct, req.tariff_shift, req.tolerance_pct)


class SeasonalityRequest(BaseModel):
    hs_code: HSCodeStr
    destinations: list[str] = Field(..., min_length=1, max_length=12)


@router.post("/ingestion/seasonality", tags=["Data Provenance"])
def load_seasonality(req: SeasonalityRequest, background: BackgroundTasks, actor: ActorContext = Depends(get_actor_context)):
    """Fetch two years of monthly imports in the background (about a minute)."""
    if not settings.enable_live_external_fetch:
        raise HTTPException(status_code=503, detail="Live data is turned off on this server.")
    from app.services.cache_service import cache_service

    markets = sorted({d.upper() for d in req.destinations if re.fullmatch(r"[A-Za-z]{2}", d)})
    marker = f"seasonality:{req.hs_code}:{','.join(markets)}"
    if cache_service.get_json(marker):
        return {"status": "already_requested"}
    cache_service.set_json(marker, {"at": datetime.now(timezone.utc).isoformat()}, ttl_seconds=600)
    background.add_task(seasonality.refresh_in_background, SessionLocal, req.hs_code, markets)
    return {"status": "started"}


# ---------------------------------------------------------------- billing


class CheckoutRequest(BaseModel):
    plan: str = Field(..., min_length=1, max_length=24)


def _billing_owner(db: Session, actor: ActorContext) -> OrganizationUser:
    from app.api.v1.routes import _is_org_owner

    if not billing.enabled():
        raise HTTPException(status_code=404, detail="Billing is not enabled.")
    user = db.get(OrganizationUser, actor.user_id)
    if not user or not _is_org_owner(db, actor):
        raise HTTPException(status_code=403, detail="Only the organization owner can manage billing.")
    return user


@router.get("/billing", tags=["Billing"])
def get_billing(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    if not billing.enabled():
        return {"enabled": False}
    plan = billing.current_plan(db, actor.org_id)
    return {"enabled": True, "plan": plan, "limits": billing.PLANS[plan],
            "available": [{"plan": p, "limits": billing.PLANS[p]} for p in billing.PLANS if p in settings.stripe_prices]}


@router.post("/billing/checkout", tags=["Billing"])
def start_checkout(req: CheckoutRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    user = _billing_owner(db, actor)
    return {"url": billing.checkout_url(db, actor.org_id, user.email, req.plan)}


@router.post("/billing/portal", tags=["Billing"])
def open_portal(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    _billing_owner(db, actor)
    return {"url": billing.portal_url(db, actor.org_id)}


@router.post("/billing/stripe-webhook", tags=["Billing"], include_in_schema=False)
async def stripe_webhook(request: Request, stripe_signature: str = Header(default=""), db: Session = Depends(get_db)):
    if not billing.enabled():
        raise HTTPException(status_code=404, detail="Billing is not enabled.")
    payload = await request.body()
    billing.verify_signature(payload, stripe_signature)
    return {"applied": billing.apply_event(db, json.loads(payload))}
