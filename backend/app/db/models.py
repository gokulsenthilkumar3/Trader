from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Country(Base):
    __tablename__ = "countries"

    iso2: Mapped[str] = mapped_column(String(2), primary_key=True)
    iso3: Mapped[str] = mapped_column(String(3), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    fx_to_usd: Mapped[float] = mapped_column(Float, nullable=False)
    standard_vat_pct: Mapped[float] = mapped_column(Float, default=0.0)
    is_reexport_hub: Mapped[bool] = mapped_column(Boolean, default=False)
    customs_disclosure_policy: Mapped[str] = mapped_column(
        String(40), default="aggregated_only"
    )  # open_manifest | aggregated_only | restricted_s135aa
    ease_of_entry_score: Mapped[float] = mapped_column(Float, default=70.0)


class HSCode(Base):
    __tablename__ = "hs_codes"

    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    revision: Mapped[str] = mapped_column(String(16), default="HS2022")
    chapter: Mapped[str] = mapped_column(String(4), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    sector: Mapped[str] = mapped_column(String(80), nullable=False)
    default_unit: Mapped[str] = mapped_column(String(24), default="NUMBER")
    cbam_covered: Mapped[bool] = mapped_column(Boolean, default=False)
    cbam_default_intensity_tco2_per_ton: Mapped[float] = mapped_column(Float, default=0.0)
    india_export_strength_score: Mapped[float] = mapped_column(Float, default=75.0)
    india_production_gap_note: Mapped[str] = mapped_column(Text, default="")


class TradeObservation(Base):
    """Non-destructive versioned trade observation retaining full provenance & context."""

    __tablename__ = "trade_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reporter_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    partner_iso2: Mapped[str] = mapped_column(String(3), index=True)
    flow: Mapped[str] = mapped_column(String(16), index=True)  # IMPORT | EXPORT | RE_EXPORT
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    classification_version: Mapped[str] = mapped_column(String(16), default="HS2022")
    period: Mapped[str] = mapped_column(String(16), index=True)
    trade_value_usd: Mapped[float] = mapped_column(Float, nullable=False)
    net_weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_unit: Mapped[str] = mapped_column(String(24), default="NUMBER")
    yoy_growth_pct: Mapped[float] = mapped_column(Float, default=0.0)
    supplier_concentration_hhi: Mapped[float] = mapped_column(Float, default=0.25)
    import_dependency_pct: Mapped[float] = mapped_column(Float, default=50.0)
    seasonal_peak_quarter: Mapped[str] = mapped_column(String(16), default="Q3-Q4")
    trade_basis: Mapped[str] = mapped_column(String(24), default="REPORTED")
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    data_status: Mapped[str] = mapped_column(
        String(32), default="SEEDED_ILLUSTRATIVE"
    )  # SEEDED_ILLUSTRATIVE | LIVE_INGESTED_OFFICIAL
    source: Mapped[str] = mapped_column(String(64), default="SEED_UN_COMTRADE_BENCHMARK")
    source_updated_at: Mapped[str] = mapped_column(String(32), default="2026-11-15")


class TradeAgreement(Base):
    __tablename__ = "trade_agreements"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    exporter_iso2: Mapped[str] = mapped_column(String(4), index=True)
    partner_iso2_list: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # in_force | signed_pending_ratification | under_negotiation
    effective_date: Mapped[str] = mapped_column(String(32), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    official_reference: Mapped[str] = mapped_column(String(240), default="")


class TariffRate(Base):
    """Versioned tariff schedule preserving historical effective rates and provenance."""

    __tablename__ = "tariff_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exporter_iso2: Mapped[str] = mapped_column(String(2), index=True)
    importer_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    agreement_id: Mapped[str | None] = mapped_column(ForeignKey("trade_agreements.id"), nullable=True)
    mfn_duty_pct: Mapped[float] = mapped_column(Float, nullable=False)
    preferential_duty_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    eligibility_status: Mapped[str] = mapped_column(String(48), default="verify_origin_rule")
    rule_of_origin: Mapped[str] = mapped_column(Text, default="")
    required_certificates: Mapped[list[str]] = mapped_column(JSON, default=list)
    ntm_requirements: Mapped[list[str]] = mapped_column(JSON, default=list)
    anti_dumping_or_safeguard_pct: Mapped[float] = mapped_column(Float, default=0.0)
    quota_note: Mapped[str] = mapped_column(String(200), default="No tariff-rate quota")
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    data_status: Mapped[str] = mapped_column(String(32), default="SEEDED_ILLUSTRATIVE")
    source: Mapped[str] = mapped_column(String(64), default="WTO_WITS_UNCTAD_TRAINS")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="2026-12-18")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, default="tenant_default")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    country_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    role: Mapped[str] = mapped_column(String(32), index=True)
    business_type: Mapped[str] = mapped_column(String(64), default="Manufacturer")
    hs_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified_kyb")
    registry_refs: Mapped[dict] = mapped_column(JSON, default=dict)
    annual_capacity_units: Mapped[int] = mapped_column(Integer, default=50000)
    estimated_annual_demand_usd: Mapped[float] = mapped_column(Float, default=0.0)
    purchasing_contact: Mapped[str] = mapped_column(
        String(160), default="trade-desk@verified-opted-in.example"
    )
    sanctions_status: Mapped[str] = mapped_column(String(32), default="clear")
    moq_units: Mapped[int] = mapped_column(Integer, default=100)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=21)
    risk_score: Mapped[float] = mapped_column(Float, default=15.0)
    dpdp_consent_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    data_provenance: Mapped[str] = mapped_column(String(64), default="OPTED_IN_DIRECTORY")
    last_updated: Mapped[str] = mapped_column(String(32), default="2026-12-01")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    products: Mapped[list["Product"]] = relationship(back_populates="company")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    origin_iso2: Mapped[str] = mapped_column(String(2), default="IN")
    unit_price_usd: Mapped[float] = mapped_column(Float, nullable=False)
    unit_weight_kg: Mapped[float] = mapped_column(Float, default=10.0)
    quantity_unit: Mapped[str] = mapped_column(String(24), default="NUMBER")
    moq_units: Mapped[int] = mapped_column(Integer, default=100)
    specifications: Mapped[dict] = mapped_column(JSON, default=dict)
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)

    company: Mapped["Company"] = relationship(back_populates="products")


class RFQ(Base):
    __tablename__ = "rfqs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, default="tenant_default")
    buyer_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    destination_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    target_unit_price_usd: Mapped[float] = mapped_column(Float, nullable=False)
    incoterm: Mapped[str] = mapped_column(String(8), default="CIF")
    required_certifications: Mapped[list[str]] = mapped_column(JSON, default=list)
    delivery_window_days: Mapped[int] = mapped_column(Integer, default=45)
    status: Mapped[str] = mapped_column(String(24), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Quotation(Base):
    __tablename__ = "quotations"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, default="tenant_default")
    rfq_id: Mapped[str] = mapped_column(ForeignKey("rfqs.id"), index=True)
    supplier_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    quoted_unit_price_usd: Mapped[float] = mapped_column(Float, nullable=False)
    confidential_floor_price_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    incoterm: Mapped[str] = mapped_column(String(8), default="FOB")
    lead_time_days: Mapped[int] = mapped_column(Integer, default=25)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradeOrder(Base):
    """Trade Execution purchase order & pre-shipment documentation workflow."""

    __tablename__ = "trade_orders"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, default="tenant_default")
    rfq_id: Mapped[str | None] = mapped_column(ForeignKey("rfqs.id"), nullable=True)
    buyer_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    supplier_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    destination_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    agreed_unit_price_usd: Mapped[float] = mapped_column(Float, nullable=False)
    incoterm: Mapped[str] = mapped_column(String(8), default="CIF")
    total_contract_value_usd: Mapped[float] = mapped_column(Float, nullable=False)
    payment_terms: Mapped[str] = mapped_column(String(64), default="30% Advance / 70% L/C at Sight")
    documents_checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="po_issued")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RawIngestionSnapshot(Base):
    """Stores raw external trade/tariff API payloads separately from normalized tables."""

    __tablename__ = "raw_ingestion_snapshots"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    query_params: Mapped[dict] = mapped_column(JSON, default=dict)
    http_status: Mapped[int] = mapped_column(Integer, default=200)
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    records_ingested: Mapped[int] = mapped_column(Integer, default=0)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    """Immutable audit log for sensitive marketplace, KYB, and data-ingestion actions."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    actor_user_id: Mapped[str] = mapped_column(String(64), index=True)
    actor_org_id: Mapped[str] = mapped_column(String(64), index=True)
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(48))
    resource_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
