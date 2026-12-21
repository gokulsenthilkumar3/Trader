"""Schema-validated demo dataset (fictional tenants for local evaluation).

The data lives in app/data/demo/demo_dataset.json, never in code. It is validated on load: unknown fields are
rejected, HS codes / countries / currencies must be well-formed, every cross-reference must resolve, and order
totals must equal quantity x price. Loaded companies are flagged data_provenance=DEMO_FICTIONAL.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import (
    Company, MarketplaceListing, OrganizationUser, Product, Quotation, RFQ, SavedReport, TradeOrder,
)
from app.schemas.trade import CurrencyStr, HSCodeStr, IncotermType, Iso2Str

DATASET_PATH = Path(__file__).resolve().parents[1] / "data" / "demo" / "demo_dataset.json"
PROVENANCE = "DEMO_FICTIONAL"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemoCompany(_Strict):
    id: str
    tenant_id: str
    name: str = Field(min_length=2)
    country_iso2: Iso2Str
    role: Literal["exporter", "importer", "distributor", "hybrid", "institutional"]
    business_type: str
    hs_codes: list[HSCodeStr]
    default_hs_code: HSCodeStr
    default_destination_iso2: Iso2Str
    certifications: list[str] = []
    verification_status: Literal["verified_kyb", "pending_kyb"]
    registry_refs: dict[str, Any] = {}
    annual_capacity_units: int = Field(ge=0)
    estimated_annual_demand_usd: float | None = Field(default=None, ge=0)
    purchasing_contact: str
    sanctions_status: Literal["clear", "review", "blocked"]
    moq_units: int = Field(ge=1)
    lead_time_days: int = Field(ge=1)
    risk_score: float = Field(ge=0, le=100)
    dpdp_consent_verified: bool
    data_provenance: Literal["DEMO_FICTIONAL"]


class DemoProduct(_Strict):
    id: str
    company_id: str
    name: str
    hs_code: HSCodeStr
    origin_iso2: Iso2Str
    unit_price_usd: float = Field(gt=0)
    unit_weight_kg: float = Field(gt=0)
    quantity_unit: str
    moq_units: int = Field(ge=1)
    certifications: list[str] = []


class DemoListing(_Strict):
    id: str
    tenant_id: str
    company_id: str
    listing_type: Literal["offer", "demand"]
    category: Literal["physical_goods", "digital_exports", "services", "other"]
    subcategory: str
    title: str
    description: str = ""
    hs_code: HSCodeStr | None = None
    price_usd: float = Field(gt=0)
    currency: CurrencyStr
    unit: str
    origin_iso2: Iso2Str
    buyer_countries: list[Iso2Str] = []
    certifications: list[str] = []


class DemoRFQ(_Strict):
    id: str
    tenant_id: str
    buyer_company_id: str
    hs_code: HSCodeStr
    title: str
    destination_iso2: Iso2Str
    quantity: int = Field(gt=0)
    target_unit_price_usd: float = Field(gt=0)
    incoterm: IncotermType
    required_certifications: list[str] = []
    delivery_window_days: int = Field(gt=0)
    status: Literal["open", "awarded", "closed"]


class DemoQuotation(_Strict):
    id: str
    tenant_id: str
    rfq_id: str
    supplier_company_id: str
    quoted_unit_price_usd: float = Field(gt=0)
    confidential_floor_price_usd: float | None = Field(default=None, gt=0)
    incoterm: IncotermType
    lead_time_days: int = Field(gt=0)
    notes: str = ""

    @model_validator(mode="after")
    def _floor_not_above_quote(self):
        if self.confidential_floor_price_usd and self.confidential_floor_price_usd > self.quoted_unit_price_usd:
            raise ValueError("confidential floor cannot exceed the quoted price")
        return self


class DemoOrder(_Strict):
    id: str
    tenant_id: str
    rfq_id: str | None
    buyer_company_id: str
    supplier_company_id: str
    hs_code: HSCodeStr
    destination_iso2: Iso2Str
    quantity: int = Field(gt=0)
    agreed_unit_price_usd: float = Field(gt=0)
    incoterm: IncotermType
    total_contract_value_usd: float
    payment_terms: str
    documents_checklist: dict[str, str]
    status: Literal["po_issued", "coo_in_progress", "shipped", "completed"]
    order_month: str = Field(pattern=r"^\d{4}-\d{2}$")

    @model_validator(mode="after")
    def _total_matches(self):
        if abs(self.total_contract_value_usd - self.quantity * self.agreed_unit_price_usd) > 0.01:
            raise ValueError(f"order {self.id}: total {self.total_contract_value_usd} != quantity x price")
        return self


class DemoSavedReport(_Strict):
    id: str
    tenant_id: str
    name: str
    description: str = ""
    config_json: dict[str, Any]
    share_token: str
    is_shared: bool


class DemoUser(_Strict):
    id: str
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str
    org_id: str
    role: Literal["exporter", "importer", "distributor", "analyst", "admin"]


class DemoDataset(_Strict):
    meta: dict[str, Any] = Field(alias="_meta")
    companies: list[DemoCompany]
    products: list[DemoProduct]
    listings: list[DemoListing]
    rfqs: list[DemoRFQ]
    quotations: list[DemoQuotation]
    orders: list[DemoOrder]
    saved_reports: list[DemoSavedReport]
    users: list[DemoUser]

    @model_validator(mode="after")
    def _references_resolve(self):
        companies = {c.id for c in self.companies}
        rfqs = {r.id for r in self.rfqs}
        problems: list[str] = []
        for p in self.products:
            if p.company_id not in companies:
                problems.append(f"product {p.id}: unknown company {p.company_id}")
        for l in self.listings:
            if l.company_id not in companies:
                problems.append(f"listing {l.id}: unknown company {l.company_id}")
        for r in self.rfqs:
            if r.buyer_company_id not in companies:
                problems.append(f"rfq {r.id}: unknown buyer {r.buyer_company_id}")
        for q in self.quotations:
            if q.rfq_id not in rfqs or q.supplier_company_id not in companies:
                problems.append(f"quotation {q.id}: unresolved rfq/supplier")
        for o in self.orders:
            if o.buyer_company_id not in companies or o.supplier_company_id not in companies or (o.rfq_id and o.rfq_id not in rfqs):
                problems.append(f"order {o.id}: unresolved company/rfq")
        for u in self.users:
            if u.org_id not in companies and u.org_id != "platform_admin":
                problems.append(f"user {u.email}: unknown org {u.org_id}")
        ids = [x.id for group in (self.companies, self.products, self.listings, self.rfqs, self.quotations, self.orders) for x in group]
        if len(ids) != len(set(ids)):
            problems.append("duplicate ids in dataset")
        if problems:
            raise ValueError("; ".join(problems))
        return self


def load_demo_dataset(path: Path = DATASET_PATH) -> DemoDataset:
    return DemoDataset.model_validate(json.loads(path.read_text(encoding="utf-8")))


def seed_demo(db: Session, password: str, sections: set[str] | None = None) -> dict[str, int]:
    """Insert the validated dataset (only into empty tables). Returns rows added per section."""
    ds = load_demo_dataset()
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    added: dict[str, int] = {}

    def want(name: str, model) -> bool:
        return (sections is None or name in sections) and db.query(model).count() == 0

    if want("companies", Company):
        db.add_all(Company(**c.model_dump(), last_updated=today) for c in ds.companies)
        added["companies"] = len(ds.companies)
        db.commit()
    for name, model, rows in (
        ("products", Product, ds.products), ("listings", MarketplaceListing, ds.listings), ("rfqs", RFQ, ds.rfqs),
        ("quotations", Quotation, ds.quotations), ("orders", TradeOrder, ds.orders),
        ("saved_reports", SavedReport, ds.saved_reports),
    ):
        if want(name, model):
            db.add_all(model(**r.model_dump()) for r in rows)
            added[name] = len(rows)
            db.commit()
    if want("users", OrganizationUser):
        pw_hash = hash_password(password)
        db.add_all(
            OrganizationUser(**u.model_dump(), password_hash=pw_hash, dpdp_consent_at=now, email_verified_at=now, is_active=True)
            for u in ds.users
        )
        added["users"] = len(ds.users)
        db.commit()
    return added
