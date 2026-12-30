from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Country(Base):
    __tablename__ = "countries"

    iso2: Mapped[str] = mapped_column(String(2), primary_key=True)
    iso3: Mapped[str] = mapped_column(String(3), index=True)
    m49_code: Mapped[str] = mapped_column(String(8), default="", index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    flag_emoji: Mapped[str] = mapped_column(String(16), default="")
    region: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subregion: Mapped[str] = mapped_column(String(64), default="")
    income_level: Mapped[str] = mapped_column(String(48), default="")
    capital_city: Mapped[str] = mapped_column(String(80), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    fx_to_usd: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    standard_vat_pct: Mapped[float] = mapped_column(Float, default=15.0)
    applied_tariff_mean_pct: Mapped[float] = mapped_column(Float, default=5.0)
    import_gdp_pct: Mapped[float] = mapped_column(Float, default=35.0)
    is_reexport_hub: Mapped[bool] = mapped_column(Boolean, default=False)
    customs_disclosure_policy: Mapped[str] = mapped_column(String(40), default="aggregated_only")
    ease_of_entry_score: Mapped[float] = mapped_column(Float, default=70.0)
    last_updated: Mapped[str] = mapped_column(String(32), default="")
    # Where each reference value came from: {"standard_vat_pct": {"source": ..., "url": ..., "as_of": ...}, ...}.
    # A field with no entry here is an unverified placeholder and the UI/landed cost say so.
    field_sources: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class HSCode(Base):
    __tablename__ = "hs_codes"

    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    revision: Mapped[str] = mapped_column(String(16), default="HS2022")
    chapter: Mapped[str] = mapped_column(String(4), index=True)
    chapter_title: Mapped[str] = mapped_column(String(240), default="")
    heading: Mapped[str] = mapped_column(String(6), default="")
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    sector: Mapped[str] = mapped_column(String(120), nullable=False)
    default_unit: Mapped[str] = mapped_column(String(24), default="u")
    cbam_covered: Mapped[bool] = mapped_column(Boolean, default=False)
    cbam_default_intensity_tco2_per_ton: Mapped[float] = mapped_column(Float, default=0.0)
    india_export_strength_score: Mapped[float] = mapped_column(Float, default=75.0)
    india_production_gap_note: Mapped[str] = mapped_column(Text, default="")


class FxRate(Base):
    """Server-cached exchange rates relative to USD."""

    __tablename__ = "fx_rates"

    currency: Mapped[str] = mapped_column(String(8), primary_key=True)
    rate_from_usd: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="open.er-api.com")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlatformRole(Base):
    """Database-driven user roles and financial perspectives."""

    __tablename__ = "platform_roles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    perspective_code: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(200), default="")


class DataSource(Base):
    """Canonical authoritative source registry replacing raw enum labels."""

    __tablename__ = "data_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)  # trade_flows | tariffs | fx | freight | agreements
    license: Mapped[str] = mapped_column(String(120), default="Official Open Data")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(32), default="official")


class TradeObservation(Base):
    """Non-destructive versioned trade observation retaining full provenance & context."""

    __tablename__ = "trade_observations"
    __table_args__ = (
        Index("ix_trade_flows_lookup", "reporter_iso2", "partner_iso2", "hs_code", "period"),
        Index("ix_trade_obs_hs_flow_period", "hs_code", "flow", "period", "is_active"),
        Index("ix_trade_obs_reporter_hs_flow", "reporter_iso2", "hs_code", "flow", "period"),
    )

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
    quantity_unit: Mapped[str] = mapped_column(String(24), default="u")
    yoy_growth_pct: Mapped[float] = mapped_column(Float, default=0.0)
    supplier_concentration_hhi: Mapped[float] = mapped_column(Float, default=0.25)
    import_dependency_pct: Mapped[float] = mapped_column(Float, default=50.0)
    seasonal_peak_quarter: Mapped[str] = mapped_column(String(16), default="Q3-Q4")
    trade_basis: Mapped[str] = mapped_column(String(24), default="REPORTED")
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    data_status: Mapped[str] = mapped_column(String(32), default="official")
    source: Mapped[str] = mapped_column(String(64), default="UN_COMTRADE_API")
    source_id: Mapped[str] = mapped_column(String(64), default="UN_COMTRADE_API", server_default="UN_COMTRADE_API")
    source_updated_at: Mapped[str] = mapped_column(String(32), default="")


class BilateralTradeFlow(Base):
    """Reported merchandise flow from a partner (the exporter) into a reporter (the importing market)."""

    __tablename__ = "bilateral_trade_flows"
    __table_args__ = (
        Index("ix_bilateral_lookup", "partner_iso2", "hs_code", "period"),
        Index("uq_bilateral_version", "reporter_iso2", "partner_iso2", "hs_code", "period", "version", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reporter_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)  # importing market
    partner_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)  # supplying country
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    period: Mapped[str] = mapped_column(String(16))
    trade_value_usd: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 with has_trade=False means "no reported trade"
    has_trade: Mapped[bool] = mapped_column(Boolean, default=True)
    net_weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    source_id: Mapped[str] = mapped_column(String(64), default="UN_COMTRADE_PUBLIC_PREVIEW")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")


class TradeAgreement(Base):
    __tablename__ = "trade_agreements"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    exporter_iso2: Mapped[str] = mapped_column(String(4), index=True)
    partner_iso2_list: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    effective_date: Mapped[str] = mapped_column(String(32), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    official_reference: Mapped[str] = mapped_column(String(240), default="")


class TariffRate(Base):
    """Versioned tariff schedule preserving historical effective rates and provenance."""

    __tablename__ = "tariff_rates"
    __table_args__ = (
        Index("ix_tariffs_lookup", "importer_iso2", "hs_code", "eligibility_status", "effective_from"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exporter_iso2: Mapped[str] = mapped_column(String(2), index=True)
    importer_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    hs_code: Mapped[str] = mapped_column(ForeignKey("hs_codes.code"), index=True)
    agreement_id: Mapped[str | None] = mapped_column(ForeignKey("trade_agreements.id"), nullable=True)
    mfn_duty_pct: Mapped[float] = mapped_column(Float, nullable=False)
    preferential_duty_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    eligibility_status: Mapped[str] = mapped_column(String(48), default="verify_origin_rule")
    effective_from: Mapped[str] = mapped_column(String(32), default="", server_default="")
    effective_to: Mapped[str] = mapped_column(String(32), default="", server_default="")
    rule_of_origin: Mapped[str] = mapped_column(Text, default="")
    required_certificates: Mapped[list[str]] = mapped_column(JSON, default=list)
    ntm_requirements: Mapped[list[str]] = mapped_column(JSON, default=list)
    anti_dumping_or_safeguard_pct: Mapped[float] = mapped_column(Float, default=0.0)
    quota_note: Mapped[str] = mapped_column(String(200), default="No tariff-rate quota")
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    data_status: Mapped[str] = mapped_column(String(32), default="official")
    source: Mapped[str] = mapped_column(String(64), default="WTO_INDIA_FTA_SCHEDULES")
    source_id: Mapped[str] = mapped_column(String(64), default="WTO_INDIA_FTA_SCHEDULES", server_default="WTO_INDIA_FTA_SCHEDULES")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")


class Notification(Base):
    """In-app notice for an organization (quote received, KYB decision, order dispute...)."""

    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(48), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(600), default="")
    link: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SanctionsEntry(Base):
    """Entity names from public sanctions lists (OFAC SDN incl. aliases, UN Security Council consolidated list)."""

    __tablename__ = "sanctions_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(24), index=True)  # OFAC_SDN | UN_SC | UK_SANCTIONS | EU_FSF
    source_uid: Mapped[str] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(400))
    name_norm: Mapped[str] = mapped_column(String(400), index=True)
    is_alias: Mapped[bool] = mapped_column(Boolean, default=False)
    country: Mapped[str] = mapped_column(String(120), default="")
    programs: Mapped[str] = mapped_column(String(200), default="")


class HsConcordance(Base):
    """Official UN Statistics Division correspondence between HS2022 and HS2017 six-digit codes."""

    __tablename__ = "hs_concordance"

    hs2022: Mapped[str] = mapped_column(String(6), primary_key=True)
    hs2017: Mapped[str] = mapped_column(String(6), primary_key=True, index=True)


class AlertRule(Base):
    """A user-defined watch: notifies when a tariff, market size or restriction status crosses a threshold."""

    __tablename__ = "alert_rules"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # tariff_below | tariff_above | market_import_above | restriction_change
    hs_code: Mapped[str | None] = mapped_column(String(6), nullable=True)
    origin_iso2: Mapped[str | None] = mapped_column(String(2), nullable=True)
    destination_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    channel: Mapped[str] = mapped_column(String(16), default="in_app")  # in_app | email
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_state: Mapped[dict] = mapped_column(JSON, default=dict)  # {"triggered": bool, "value": ..., "checked_at": ...}
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # also the claim token, see alerts.check_rule
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MfnTariff(Base):
    """Most-favoured-nation applied tariff per importer and HS6 (origin-independent), from WITS/TRAINS."""

    __tablename__ = "mfn_tariffs"
    __table_args__ = (Index("ix_mfn_lookup", "importer_iso2", "hs_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    hs_code: Mapped[str] = mapped_column(String(6), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_pct: Mapped[float] = mapped_column(Float, nullable=False)  # simple average over national tariff lines
    min_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    tariff_lines: Mapped[int] = mapped_column(Integer, default=0)
    measure: Mapped[str] = mapped_column(String(16), default="reported")  # reported | aveestimated
    reporter_code: Mapped[str] = mapped_column(String(8), default="")  # WITS reporter used (EU = 918)
    source_id: Mapped[str] = mapped_column(String(64), default="WITS_TRAINS")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")


class PreferentialTariff(Base):
    """Lane-specific (importer, exporter, HS6) tariff looked up lazily from WITS and cached, including
    "no preference" outcomes so they are not refetched."""

    __tablename__ = "preferential_tariffs"
    __table_args__ = (Index("ix_pref_lookup", "importer_iso2", "exporter_iso2", "hs_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    exporter_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    hs_code: Mapped[str] = mapped_column(String(6), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tariff_type: Mapped[str] = mapped_column(String(8), default="MFN")  # PREF (preferential) | MFN (no preference)
    avg_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_id: Mapped[str] = mapped_column(String(64), default="WITS_TRAINS")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g. US HTS chapter 99 provisions cited for the product


class NtmProfile(Base):
    """Share of an importer's products in one sector that face a type of non-tariff measure (UNCTAD TRAINS via WITS).
    Sector-level, not product-level: the product-level data needs a WITS login. Years differ by country (2012-2017)."""

    __tablename__ = "ntm_profiles"
    __table_args__ = (Index("ix_ntm_lookup", "importer_iso2", "sector"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    sector: Mapped[str] = mapped_column(String(32), nullable=False)
    ntm_code: Mapped[str] = mapped_column(String(1), nullable=False)  # A (SPS), B (TBT), C (inspection), E (licences/quotas)...
    frequency_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # share of products affected
    coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # share of import value affected
    affected_products: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_id: Mapped[str] = mapped_column(String(64), default="UNCTAD_TRAINS_NTM")


class TradeRemedy(Base):
    """Anti-dumping, countervailing and additional duties an importing customs area adds on top of the tariff, per origin and HS6.
    Rates differ by exporting company: min_pct is the lowest company rate and max_pct the residual rate for everyone else."""

    __tablename__ = "trade_remedies"
    __table_args__ = (Index("ix_remedy_lookup", "importer_area", "origin_iso2", "hs_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_area: Mapped[str] = mapped_column(String(8), nullable=False)  # "EU" (applies to all 27 members)
    origin_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    hs_code: Mapped[str] = mapped_column(String(6), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)  # ANTIDUMPING | COUNTERVAIL | ADDITIONAL
    min_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_specific_duty: Mapped[bool] = mapped_column(Boolean, default=False)  # also/only an amount per tonne or unit
    cn_codes: Mapped[int] = mapped_column(Integer, default=0)  # how many 10-digit codes under this HS6 are covered
    legal_base: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_id: Mapped[str] = mapped_column(String(64), default="EU_TARIC_TRADE_REMEDIES")


class PreferentialPartner(Base):
    """An importer grants at least one preferential (below-MFN) tariff line to this partner, observed in
    WITS/TRAINS. Covers FTAs, customs unions, GSP and other unilateral schemes (scheme names are not in the feed)."""

    __tablename__ = "preferential_partners"
    __table_args__ = (Index("ix_pref_partner", "importer_iso2", "partner_iso2"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    partner_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    sample_products_with_preference: Mapped[int] = mapped_column(Integer, default=0)
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_id: Mapped[str] = mapped_column(String(64), default="WITS_TRAINS")
    retrieved_at: Mapped[str] = mapped_column(String(32), default="")


class CountryNote(Base):
    """Country-level trade alerts, regulatory notices, and risk indicators."""

    __tablename__ = "country_notes"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    country_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    kind: Mapped[str] = mapped_column(String(24), index=True)  # risk | news | regulation
    severity: Mapped[str] = mapped_column(String(16), default="info")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(120), default="Official Trade Notice")
    published_at: Mapped[str] = mapped_column(String(32), default="")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True, default="tenant_default")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    country_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    role: Mapped[str] = mapped_column(String(32), index=True)
    business_type: Mapped[str] = mapped_column(String(64), default="Manufacturer")
    hs_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    default_hs_code: Mapped[str] = mapped_column(String(12), default="850152", server_default="850152")
    default_destination_iso2: Mapped[str] = mapped_column(String(2), default="US", server_default="US")
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified_kyb")
    registry_refs: Mapped[dict] = mapped_column(JSON, default=dict)
    annual_capacity_units: Mapped[int] = mapped_column(Integer, default=50000)
    estimated_annual_demand_usd: Mapped[float] = mapped_column(Float, default=0.0)
    purchasing_contact: Mapped[str] = mapped_column(String(160), default="")
    sanctions_status: Mapped[str] = mapped_column(String(32), default="clear")
    moq_units: Mapped[int] = mapped_column(Integer, default=100)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=21)
    risk_score: Mapped[float] = mapped_column(Float, default=15.0)
    dpdp_consent_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    data_provenance: Mapped[str] = mapped_column(String(64), default="OPTED_IN_DIRECTORY")
    kyb_valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # null = no expiry recorded
    last_updated: Mapped[str] = mapped_column(String(32), default="")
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
    quantity_unit: Mapped[str] = mapped_column(String(24), default="u")
    moq_units: Mapped[int] = mapped_column(Integer, default=100)
    specifications: Mapped[dict] = mapped_column(JSON, default=dict)
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)

    company: Mapped["Company"] = relationship(back_populates="products")


class MarketplaceListing(Base):
    """Unified cross-border marketplace listings across Physical, Digital, Services & Other."""

    __tablename__ = "marketplace_listings"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    listing_type: Mapped[str] = mapped_column(String(24), index=True)  # offer | demand
    category: Mapped[str] = mapped_column(
        String(32), index=True
    )  # physical_goods | digital_exports | services | other
    subcategory: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    hs_code: Mapped[str | None] = mapped_column(ForeignKey("hs_codes.code"), nullable=True)
    price_usd: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    unit: Mapped[str] = mapped_column(String(32), default="unit")
    origin_iso2: Mapped[str] = mapped_column(ForeignKey("countries.iso2"), index=True)
    buyer_countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TradeOrder(Base):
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
    payment_status: Mapped[str] = mapped_column(String(16), default="unpaid", server_default="unpaid")  # unpaid|declared|part_paid|paid
    payment_reference: Mapped[str] = mapped_column(String(120), default="", server_default="")
    payment_declared_usd: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    payment_received_usd: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    order_month: Mapped[str] = mapped_column(String(16), default="2026-12")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RawIngestionSnapshot(Base):
    __tablename__ = "raw_ingestion_snapshots"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    query_params: Mapped[dict] = mapped_column(JSON, default=dict)
    http_status: Mapped[int] = mapped_column(Integer, default=200)
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    records_ingested: Mapped[int] = mapped_column(Integer, default=0)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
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


class UserPreference(Base):
    """Per-organization/user UI preferences (theme, accent color, table density)."""

    __tablename__ = "user_preferences"

    tenant_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    theme: Mapped[str] = mapped_column(String(16), default="light")  # light | dark
    accent: Mapped[str] = mapped_column(String(24), default="teal")  # teal | indigo | emerald | amber | slate
    density: Mapped[str] = mapped_column(String(24), default="comfortable")
    default_hs_code: Mapped[str] = mapped_column(String(12), default="850152")
    default_currency: Mapped[str] = mapped_column(String(8), default="USD")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedReport(Base):
    """Saved custom analytics dashboards, widget grid layouts & shareable snapshot links."""

    __tablename__ = "saved_reports"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="")
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    share_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradeScheme(Base):
    """Country- and HS-specific export schemes, duty drawbacks, grants, sponsorships & structural bottlenecks."""

    __tablename__ = "trade_schemes"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    country_iso2: Mapped[str] = mapped_column(String(4), index=True)  # Origin or destination ISO2, or 'ALL'
    hs_chapter: Mapped[str] = mapped_column(String(8), index=True, default="ALL")
    perspective: Mapped[str] = mapped_column(String(32), index=True, default="exporter")
    kind: Mapped[str] = mapped_column(String(24), index=True)  # scheme | incentive | grant | sponsorship | problem
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    benefit_value: Mapped[str] = mapped_column(String(120), default="")
    eligibility: Mapped[str] = mapped_column(String(240), default="")
    official_url: Mapped[str] = mapped_column(String(240), default="")
    source: Mapped[str] = mapped_column(String(120), default="Official Trade Notice")


class IntegrationSetting(Base):
    """API keys, webhooks, scheduled email digests, Google Sheets & Outlook connectors."""

    __tablename__ = "integration_settings"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)  # api_key | webhook | scheduled_report | google_sheets | outlook
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    target: Mapped[str] = mapped_column(String(300), default="")
    schedule_cron: Mapped[str] = mapped_column(String(64), default="")
    secret_prefix: Mapped[str] = mapped_column(String(32), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    key_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)  # api_key only: SHA-256 of the whole key
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # scheduled_report only
    last_result: Mapped[str] = mapped_column(String(200), default="", server_default="")


class MessageThread(Base):
    """One conversation between a buyer and a supplier about an RFQ or an order."""

    __tablename__ = "message_threads"
    __table_args__ = (UniqueConstraint("context_type", "context_id", "supplier_company_id", name="uq_message_thread"),)

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    context_type: Mapped[str] = mapped_column(String(8), nullable=False)  # rfq | order
    context_id: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    buyer_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    supplier_company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    buyer_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    supplier_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thread_id: Mapped[str] = mapped_column(ForeignKey("message_threads.id"), index=True)
    sender_org_id: Mapped[str] = mapped_column(String(48), index=True)
    sender_user_id: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Shipment(Base):
    """Carrier and dates for an order. The supplier keeps it up to date; TradeBridge does not poll carriers."""

    __tablename__ = "shipments"

    order_id: Mapped[str] = mapped_column(ForeignKey("trade_orders.id"), primary_key=True)
    carrier: Mapped[str] = mapped_column(String(80), nullable=False)
    tracking_number: Mapped[str] = mapped_column(String(80), default="")
    mode: Mapped[str] = mapped_column(String(8), default="SEA")  # SEA | AIR | ROAD | RAIL
    origin_port: Mapped[str] = mapped_column(String(80), default="")
    destination_port: Mapped[str] = mapped_column(String(80), default="")
    eta: Mapped[str] = mapped_column(String(10), default="")  # YYYY-MM-DD
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ShipmentEvent(Base):
    __tablename__ = "shipment_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("trade_orders.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[str] = mapped_column(String(300), default="")
    occurred_on: Mapped[str] = mapped_column(String(10), nullable=False)  # YYYY-MM-DD
    recorded_by_org_id: Mapped[str] = mapped_column(String(48))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MonthlyImport(Base):
    """One country's total imports of a product in one month (UN Comtrade), used for seasonality."""

    __tablename__ = "monthly_imports"

    reporter_iso2: Mapped[str] = mapped_column(String(2), primary_key=True)
    hs_code: Mapped[str] = mapped_column(String(6), primary_key=True)
    period: Mapped[str] = mapped_column(String(6), primary_key=True)  # YYYYMM
    value_usd: Mapped[float] = mapped_column(Float, nullable=False)


class TariffQuota(Base):
    """An EU tariff quota (lower duty up to a fixed volume) that touches an origin and HS6 code."""

    __tablename__ = "tariff_quotas"
    __table_args__ = (Index("ix_quota_lookup", "importer_area", "origin_iso2", "hs_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    importer_area: Mapped[str] = mapped_column(String(8), nullable=False)
    origin_iso2: Mapped[str] = mapped_column(String(2), nullable=False)  # "**" = any origin
    hs_code: Mapped[str] = mapped_column(String(6), nullable=False)
    order_number: Mapped[str] = mapped_column(String(12), nullable=False)
    in_quota_duty: Mapped[str] = mapped_column(String(120), default="")
    source_id: Mapped[str] = mapped_column(String(64), default="EU_TARIC_QUOTAS")


class OrgSubscription(Base):
    """An organization's paid plan, kept in step with Stripe by signed webhooks."""

    __tablename__ = "org_subscriptions"

    org_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    plan: Mapped[str] = mapped_column(String(24), default="free")
    status: Mapped[str] = mapped_column(String(24), default="active")
    stripe_customer_id: Mapped[str] = mapped_column(String(64), default="")
    stripe_subscription_id: Mapped[str] = mapped_column(String(64), default="")
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_event_at: Mapped[int] = mapped_column(Integer, default=0)  # Stripe event time; older events are ignored


class FreightLane(Base):
    """Benchmark freight rates & transit times persisted in DB."""

    __tablename__ = "freight_lanes"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    origin_iso2: Mapped[str] = mapped_column(String(2), index=True)
    destination_iso2: Mapped[str] = mapped_column(String(2), index=True)
    mode: Mapped[str] = mapped_column(String(16), index=True, default="SEA_FCL")
    rate_per_kg_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.45)
    min_charge_usd: Mapped[float] = mapped_column(Float, nullable=False, default=350.0)
    transit_days: Mapped[str] = mapped_column(String(32), default="18-26 days")
    source_id: Mapped[str] = mapped_column(String(64), default="TRADEBRIDGE_FREIGHT_BENCHMARK")
    updated_at: Mapped[str] = mapped_column(String(32), default="")


class IngestionJob(Base):
    """Background & on-demand trade ingestion job state, retry count, and audit log."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    hs_code: Mapped[str] = mapped_column(String(12), index=True)
    origin_iso2: Mapped[str] = mapped_column(String(2), default="IN")
    destination_iso2: Mapped[str] = mapped_column(String(4), default="")
    status: Mapped[str] = mapped_column(String(24), index=True, default="pending")  # pending | running | completed | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    records_ingested: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DocumentVault(Base):
    """Private tenant-isolated trade & compliance document vault (CoO, Invoice, BL, KYB)."""

    __tablename__ = "document_vault"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True)
    resource_type: Mapped[str] = mapped_column(String(32), index=True)  # order | company | rfq
    resource_id: Mapped[str] = mapped_column(String(64), index=True)
    doc_category: Mapped[str] = mapped_column(String(64), default="commercial_invoice")
    filename: Mapped[str] = mapped_column(String(240), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), default="application/pdf")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(24), default="local")
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    uploaded_by_user_id: Mapped[str] = mapped_column(String(64), default="demo_user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OrganizationUser(Base):
    """Authenticated user account bound to a single organization and RBAC role."""

    __tablename__ = "organization_users"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    org_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    role: Mapped[str] = mapped_column(String(32), default="exporter")
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    dpdp_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookDelivery(Base):
    """Immutable log of HMAC-signed outbound webhook dispatches & SSRF safety outcomes."""

    __tablename__ = "webhook_deliveries"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    integration_id: Mapped[str] = mapped_column(ForeignKey("integration_settings.id"), index=True)
    tenant_id: Mapped[str] = mapped_column(String(48), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    target_url: Mapped[str] = mapped_column(String(320), default="")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    signature_header: Mapped[str] = mapped_column(String(160), default="")
    delivery_status: Mapped[str] = mapped_column(String(32), default="dry_run")  # delivered | dry_run | blocked_ssrf | failed
    http_status: Mapped[int] = mapped_column(Integer, default=0)
    response_snippet: Mapped[str] = mapped_column(String(300), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)  # set while queued
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ObservedFreight(Base):
    """Real shipping charges paid on US imports (US Census Bureau merchandise import files): charges and weight by
    origin country, HS6 and mode. Applies to lanes INTO the United States only."""

    __tablename__ = "observed_freight"
    __table_args__ = (Index("ix_observed_freight_lane", "origin_iso2", "hs_code", "mode"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    origin_iso2: Mapped[str] = mapped_column(String(2), nullable=False)
    hs_code: Mapped[str] = mapped_column(String(6), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)  # SEA | AIR
    usd_per_kg: Mapped[float] = mapped_column(Float, nullable=False)
    charges_pct_of_value: Mapped[float] = mapped_column(Float, nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    value_usd: Mapped[float] = mapped_column(Float, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    source_id: Mapped[str] = mapped_column(String(32), default="US_CENSUS_IMPORT_CHARGES")
