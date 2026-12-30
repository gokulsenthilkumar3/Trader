from typing import Annotated, Generic, Literal, TypeVar
from pydantic import BaseModel, Field, StringConstraints, field_validator

HSCodeStr = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]
CurrencyStr = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")]
Iso2Str = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{2}$")]

T = TypeVar("T")


def _check_password_strength(v: str) -> str:
    classes = sum([any(c.islower() for c in v), any(c.isupper() for c in v), any(c.isdigit() for c in v), any(not c.isalnum() for c in v)])
    if classes < 3:
        raise ValueError("Password must mix at least three of: lowercase, uppercase, digits, symbols")
    return v

IncotermType = Literal["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
FinancialPerspective = Literal[
    "manufacturer",
    "exporter",
    "freight_forwarder",
    "importer",
    "distributor",
    "retailer",
    "end_customer",
]


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    page: int
    pageSize: int
    total: int
    totalPages: int


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    api_version: str = "v1"
    db_engine: str
    countries_count: int
    hs_codes_count: int
    observations_count: int
    listings_count: int
    orders_count: int
    pending_orders_count: int = 0
    open_rfqs_count: int = 0
    last_ingested_at: str | None


class CountrySummary(BaseModel):
    iso2: str
    iso3: str
    name: str
    flag_emoji: str
    region: str
    subregion: str
    income_level: str
    capital_city: str
    latitude: float | None
    longitude: float | None
    currency: str
    fx_to_usd: float
    standard_vat_pct: float
    applied_tariff_mean_pct: float
    import_gdp_pct: float
    is_reexport_hub: bool
    customs_disclosure_policy: str
    ease_of_entry_score: float
    field_sources: dict | None = None  # which reference values are sourced; absent keys are unverified placeholders


class CountriesPaginatedResponse(PaginatedResponse[CountrySummary]):
    regions: list[str]


class HSCodeSummary(BaseModel):
    code: str
    revision: str
    chapter: str
    chapter_title: str
    heading: str
    title: str
    sector: str
    default_unit: str
    cbam_covered: bool
    cbam_default_intensity_tco2_per_ton: float
    india_export_strength_score: float


class ProductsPaginatedResponse(PaginatedResponse[HSCodeSummary]):
    chapters: list[dict]


class RoleSummary(BaseModel):
    id: str
    label: str
    perspective_code: str
    description: str


class OrganizationSummary(BaseModel):
    id: str
    name: str
    country_iso2: str
    flag_emoji: str
    role: str
    verification_status: str
    default_hs_code: str = "850152"
    default_destination_iso2: str = "US"
    hs_portfolio: list[str] = Field(default_factory=list)


class TradeFlowRecord(BaseModel):
    reporter_iso2: str
    reporter_name: str
    partner_iso2: str
    flow: str
    hs_code: str
    classification_version: str
    period: str
    trade_value_usd: float
    net_weight_kg: float
    quantity: float
    quantity_unit: str
    unit_value_usd: float | None
    yoy_growth_pct: float
    import_dependency_pct: float
    supplier_concentration_hhi: float
    is_reexport_hub: bool
    source: str
    source_updated_at: str


class YearlyTrendPoint(BaseModel):
    period: str
    total_import_value_usd: float
    avg_unit_value_usd: float
    yoy_growth_pct: float


class CompetitorExporterRow(BaseModel):
    exporter_iso2: str
    exporter_name: str
    flag_emoji: str
    export_value_usd: float
    avg_export_unit_value_usd: float
    market_share_pct: float
    yoy_growth_pct: float


class ProductIntelligenceResponse(BaseModel):
    hs_code: str
    title: str
    sector: str
    default_unit: str
    cbam_covered: bool
    global_import_value_usd: float
    avg_global_unit_value_usd: float
    yearly_trends: list[YearlyTrendPoint]
    top_competitor_exporters: list[CompetitorExporterRow]


class ScoringWeights(BaseModel):
    demand: float = Field(default=20.0, ge=0, le=100)
    growth: float = Field(default=12.0, ge=0, le=100)
    volume: float = Field(default=12.0, ge=0, le=100)
    price: float = Field(default=14.0, ge=0, le=100)
    tariff: float = Field(default=14.0, ge=0, le=100)
    competition: float = Field(default=10.0, ge=0, le=100)
    logistics: float = Field(default=10.0, ge=0, le=100)
    risk: float = Field(default=8.0, ge=0, le=100)


class OpportunitySearchRequest(BaseModel):
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    hs_code: HSCodeStr = Field(..., description="6-digit HS code")
    quantity: int = Field(default=1000, ge=1)
    exporter_unit_price_usd: float | None = Field(default=None, gt=0, le=1e9, description="Your cost per unit (or per kg when unit_weight_kg is 1)")
    unit_weight_kg: float | None = Field(default=None, gt=0, le=1e6, description="Weight of one unit, so a per-unit cost can be compared with per-kg import prices")
    target_markets: list[str] | None = Field(default=None)
    search: str = Field(default="")
    fta_only: bool = False
    apply_preferential_fta: bool = True
    verified_cbam_intensity_tco2_per_ton: float | None = Field(default=None, ge=0)
    perspective: FinancialPerspective = "exporter"
    sort_by: str = "overall_priority_score"
    sort_dir: Literal["asc", "desc"] = "desc"
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=8, ge=1, le=200)
    weights: ScoringWeights | None = None
    volume_focus: bool = False
    include_restricted: bool = False
    min_market_import_usd: float = Field(default=250_000.0, ge=0, le=1e12, description="Ignore markets importing less than this per year")
    price_outlier_factor: float = Field(default=4.0, ge=1.5, le=100.0, description="Hide margins when a market's unit value is this many times above/below the global median")


class OpportunityVerdict(BaseModel):
    verdict: Literal["Strong", "Watch", "Avoid"]
    headline: str
    reasons: list[str]
    best_incoterm: IncotermType
    required_documents: list[str]
    top_competitors: list[dict]
    buyer_segments: list[str]
    step_by_step_guide: list[str]


class OpportunityScoreBreakdown(BaseModel):
    market_attractiveness: float
    trade_feasibility: float
    commercial_profitability_score: float
    overall_priority_score: float
    estimated_landed_unit_cost_usd: float
    benchmark_market_unit_value_usd: float
    estimated_unit_margin_usd: float
    estimated_total_profit_usd: float
    margin_pct: float
    confidence: Literal["high", "medium", "low"]
    factor_scores: dict[str, float] = Field(default_factory=dict)


class OpportunitySignal(BaseModel):
    code: str
    label: str
    detail: str
    severity: Literal["positive", "caution", "risk"]


class RestrictionNotice(BaseModel):
    level: Literal["embargo", "sectoral", "targeted"]
    regimes: list[str]
    summary: str
    sources: list[str]


class MarketOpportunityResult(BaseModel):
    country_iso2: str
    country_iso3: str
    country_name: str
    flag_emoji: str
    region: str
    import_value_usd: float
    import_quantity: float = 0.0
    net_weight_kg: float = 0.0
    quantity_unit: str = "u"
    volume_rank: int = 0
    value_rank: int = 0
    high_volume_low_competition: bool = False
    yoy_growth_pct: float
    benchmark_unit_value_usd: float
    mfn_duty_pct: float
    effective_duty_pct: float
    agreement_name: str | None
    agreement_status: str | None
    cbam_cost_per_unit_usd: float
    is_reexport_hub: bool
    customs_disclosure_policy: str
    data_status: str
    source: str
    source_label: str = ""
    source_updated_at: str
    classification_version: str
    sparkline: list[float]
    origin_import_value_usd: float | None = None  # what the origin already sells into this market (reported)
    origin_share_pct: float | None = None
    origin_trade_status: Literal["reported", "no_reported_trade", "not_available"] = "not_available"
    restriction: RestrictionNotice | None = None
    scores: OpportunityScoreBreakdown
    signals: list[OpportunitySignal]
    verdict: OpportunityVerdict | None = None
    rationale: str


class OpportunitySearchResponse(BaseModel):
    hs_code: str
    hs_title: str
    origin_country: str
    quantity: int
    items: list[MarketOpportunityResult]
    page: int
    pageSize: int
    total: int
    totalPages: int
    summary: dict


class LandedCostRequest(BaseModel):
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    destination_country: str = Field(default="DE", min_length=2, max_length=2)
    hs_code: HSCodeStr = Field(default="850152")
    quantity: int = Field(default=1000, ge=1)
    unit_factory_cost_usd: float = Field(default=120.0, gt=0)
    unit_weight_kg: float = Field(default=18.0, gt=0)
    incoterm: IncotermType = "CIF"
    apply_preferential_fta: bool = True
    include_recoverable_vat: bool = False
    display_currency: CurrencyStr = "USD"
    target_buyer_selling_price_usd: float | None = Field(default=None, gt=0)
    cbam_carbon_price_eur_per_ton: float = Field(default=75.0, ge=0)
    verified_emissions_tco2_per_ton: float | None = Field(default=None, ge=0)
    perspective: FinancialPerspective = "exporter"
    export_packaging_total_usd: float | None = Field(default=None, ge=0)
    inland_freight_total_usd: float | None = Field(default=None, ge=0)
    export_docs_total_usd: float | None = Field(default=None, ge=0)
    international_freight_total_usd: float | None = Field(default=None, ge=0)
    insurance_total_usd: float | None = Field(default=None, ge=0)
    insurance_pct_of_cif: float = Field(default=0.5, ge=0, le=5)
    insurance_base: Literal["110_CIF", "100_CIF", "CFR"] = "110_CIF"
    destination_clearance_total_usd: float | None = Field(default=None, ge=0)
    freight_mode: Literal["SEA_FCL", "SEA_LCL", "AIR"] = "SEA_FCL"
    additional_duty_pct: float = Field(default=0.0, ge=0, le=1000, description="Extra duty you know applies, such as anti-dumping or US Section 301")
    freight_sensitivity_pct: float = Field(default=0.0, ge=-50, le=100)
    fx_sensitivity_pct: float = Field(default=0.0, ge=-50, le=100)


class LandedCostLineItem(BaseModel):
    component: str
    scope: Literal["seller_quote", "buyer_cost", "cash_flow_recoverable"] = "buyer_cost"
    total_usd: float
    per_unit_usd: float
    amount_display: float = 0.0
    currency: str = "USD"
    included_in_incoterm_quote: bool
    method: str = ""
    source_id: str = ""
    source_label: str = ""
    as_of: str = ""
    note: str


class LandedCostResponse(BaseModel):
    origin_country: str
    destination_country: str
    hs_code: str
    incoterm: IncotermType
    perspective: FinancialPerspective
    display_currency: str
    fx_rate_usd_to_display: float
    fx_rate_as_of: str = ""
    quantity: int
    quoted_price_total_usd: float
    quoted_price_per_unit_usd: float
    total_landed_cost_usd: float
    landed_cost_per_unit_usd: float
    recoverable_vat_total_usd: float
    recoverable_vat_per_unit_usd: float
    recoverable_vat: dict = Field(default_factory=dict)
    seller_summary: dict = Field(default_factory=dict)
    cbam_total_usd: float
    cbam_per_unit_usd: float
    applicable_duty_pct: float
    agreement_used: str | None
    tariff_data_status: str
    tariff_source: str
    tariff_source_label: str = ""
    tariff_retrieved_at: str
    benchmark_buyer_price_usd: float
    benchmark_price_source: Literal["USER_INPUT", "UN_COMTRADE_UNIT_VALUE", "NONE"] = "NONE"
    benchmark_price_source_label: str = ""
    estimated_gross_spread_total_usd: float
    estimated_gross_spread_pct: float
    required_documents: list[str] = Field(default_factory=list)
    line_items: list[LandedCostLineItem]
    warnings: list[str]


class TariffComparisonItem(BaseModel):
    exporter_iso2: str
    importer_iso2: str
    importer_name: str
    flag_emoji: str
    region: str
    hs_code: str
    mfn_duty_pct: float
    preferential_duty_pct: float | None
    effective_duty_pct: float
    duty_saving_pct_points: float
    agreement_id: str | None
    agreement_name: str | None
    agreement_status: str | None
    effective_from: str = ""
    eligibility_status: str
    rule_of_origin: str
    required_certificates: list[str]
    ntm_requirements: list[str]
    quota_note: str
    cbam_covered: bool
    data_status: str
    source: str
    source_label: str = ""
    retrieved_at: str


class CompanyProfile(BaseModel):
    id: str
    name: str
    country_iso2: str
    role: str
    business_type: str
    hs_codes: list[str]
    certifications: list[str]
    verification_status: str
    registry_refs: dict | None = None  # this and the next three marked fields: own company and reviewers only
    annual_capacity_units: int
    estimated_annual_demand_usd: float
    purchasing_contact: str | None = None  # restricted
    sanctions_status: str | None = None  # restricted
    moq_units: int
    lead_time_days: int
    risk_score: float | None = None  # restricted
    dpdp_consent_verified: bool
    data_provenance: str
    last_updated: str


class CompanyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    country_iso2: str = Field(default="IN", min_length=2, max_length=2)
    role: Literal["exporter", "importer", "distributor", "hybrid", "institutional"] = "exporter"
    business_type: str = "Manufacturer"
    hs_codes: list[HSCodeStr] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    iec_or_reg_id: str = Field(default="")
    gstin_or_tax_id: str = Field(default="")
    annual_capacity_units: int = Field(default=25000, ge=1)
    moq_units: int = Field(default=100, ge=1)
    lead_time_days: int = Field(default=21, ge=1)
    dpdp_consent_verified: bool = True


class MarketplaceListingItem(BaseModel):
    id: str
    company_id: str
    company_name: str
    listing_type: str
    category: str
    subcategory: str
    title: str
    description: str
    hs_code: str | None
    price_usd: float
    currency: str
    unit: str
    origin_iso2: str
    origin_name: str
    origin_flag: str
    buyer_countries: list[str]
    certifications: list[str]
    status: str
    is_demo: bool = False  # listing belongs to a fictional demo company


class MarketplaceListingCreateRequest(BaseModel):
    company_id: str
    listing_type: Literal["offer", "demand"] = "offer"
    category: Literal["physical_goods", "digital_exports", "services", "other"]
    subcategory: str = Field(..., min_length=2)
    title: str = Field(..., min_length=3)
    description: str = ""
    hs_code: HSCodeStr | None = None
    price_usd: float = Field(..., gt=0, le=1e9)
    currency: CurrencyStr = "USD"
    unit: str = "unit"
    buyer_countries: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)


class RFQCreateRequest(BaseModel):
    buyer_company_id: str
    hs_code: HSCodeStr
    title: str = Field(..., min_length=3, max_length=200)
    destination_iso2: Iso2Str
    quantity: int = Field(gt=0, le=1_000_000_000)
    target_unit_price_usd: float = Field(gt=0)
    incoterm: IncotermType = "CIF"
    required_certifications: list[str] = Field(default_factory=list)
    delivery_window_days: int = Field(default=45, gt=0)


class QuotationCreateRequest(BaseModel):
    rfq_id: str
    supplier_company_id: str
    quoted_unit_price_usd: float = Field(gt=0)
    confidential_floor_price_usd: float | None = Field(default=None, gt=0)
    incoterm: IncotermType = "CIF"
    lead_time_days: int = Field(default=25, gt=0)
    notes: str = ""
    valid_days: int = Field(default=14, ge=1, le=90, description="How long the buyer can accept this quotation")


class TradeOrderCreateRequest(BaseModel):
    rfq_id: str | None = None
    buyer_company_id: str
    supplier_company_id: str
    hs_code: HSCodeStr
    destination_iso2: Iso2Str
    quantity: int = Field(gt=0, le=1_000_000_000)
    agreed_unit_price_usd: float = Field(gt=0)
    incoterm: IncotermType = "CIF"
    payment_terms: str = "30% Advance / 70% Irrevocable L/C"


class FreightQuoteRequest(BaseModel):
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    destination_country: str = Field(default="GB", min_length=2, max_length=2)
    total_weight_kg: float = Field(default=10000.0, gt=0)
    mode: Literal["SEA_FCL", "SEA_LCL", "AIR"] = "SEA_FCL"
    hs_code: HSCodeStr | None = None


class RiskAssessRequest(BaseModel):
    company_id: str | None = None
    destination_country: str = Field(default="GB", min_length=2, max_length=2)
    transaction_value_usd: float = Field(default=100000.0, gt=0)
    payment_method: Literal["LC", "TT_ADVANCE", "OPEN_ACCOUNT", "CAD"] = "LC"


class MatchCandidate(BaseModel):
    supplier_id: str
    supplier_name: str
    country_iso2: str
    verification_status: str
    match_score: float
    passed_hard_filters: bool
    filter_failures: list[str]
    factor_breakdown: dict[str, float]
    estimated_unit_price_usd: float
    estimated_landed_cost_usd: float
    lead_time_days: int


class NegotiationAnalysisRequest(BaseModel):
    hs_code: HSCodeStr
    destination_iso2: Iso2Str
    seller_quoted_unit_price_usd: float = Field(gt=0)
    buyer_target_unit_price_usd: float = Field(gt=0)
    confidential_seller_floor_usd: float | None = Field(default=None, gt=0)


class NegotiationAnalysisResponse(BaseModel):
    hs_code: str
    destination_iso2: str
    seller_quoted_unit_price_usd: float
    buyer_target_unit_price_usd: float
    market_benchmark_low_usd: float
    market_benchmark_median_usd: float
    market_benchmark_high_usd: float
    suggested_counteroffer_usd: float
    feasible_overlap: bool
    guidance: str


class AdvisorQueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    hs_code: HSCodeStr | None = None
    perspective: FinancialPerspective = "exporter"
    org_id: str | None = None


class AdvisorQueryResponse(BaseModel):
    question: str
    answer: str
    engine: str = "deterministic"  # or the LLM model that worded the answer
    cited_records: list[dict]
    recommended_next_actions: list[str]
    grounding_note: str


class TradeSchemeItem(BaseModel):
    id: str
    country_iso2: str
    hs_chapter: str
    perspective: str
    kind: str
    title: str
    summary: str
    benefit_value: str
    eligibility: str
    official_url: str
    source: str


class PerspectiveBriefResponse(BaseModel):
    perspective: FinancialPerspective
    headline: str
    subheadline: str
    product_description: str
    demand_summary: str
    recommended_charts: list[str]
    tailored_kpis: list[dict]
    next_best_actions: list[dict]
    schemes_and_incentives: list[TradeSchemeItem]
    grants_and_sponsorships: list[TradeSchemeItem]
    operational_problems: list[TradeSchemeItem]


class UserPreferenceSchema(BaseModel):
    tenant_id: str = "default"
    theme: Literal["light", "dark"] = "light"
    accent: Literal["teal", "indigo", "emerald", "amber", "slate"] = "teal"
    density: Literal["comfortable", "compact"] = "comfortable"
    default_hs_code: str = "850152"
    default_currency: str = "USD"


class SavedReportCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    description: str = ""
    config_json: dict = Field(default_factory=dict)
    is_shared: bool = False  # sharing is opt-in: anyone holding the share link can read the report


class IntegrationCreateRequest(BaseModel):
    kind: Literal["api_key", "webhook", "scheduled_report", "google_sheets", "outlook"]
    name: str = Field(..., min_length=2)
    target: str = ""
    schedule_cron: str = ""
    config_json: dict = Field(default_factory=dict)


class ExportTableRequest(BaseModel):
    format: Literal["csv", "xlsx", "pdf", "ics"]
    title: str = Field(default="TradeBridge Report", max_length=200)
    subtitle: str = Field(default="", max_length=300)
    summary_lines: list[str] = Field(default_factory=list, max_length=50)
    rows: list[dict] = Field(default_factory=list, max_length=20000)


class OrderStatusUpdateRequest(BaseModel):
    status: Literal["po_issued", "coo_in_progress", "shipped", "completed"]


class OrderDocumentUpdateRequest(BaseModel):
    document_name: str = Field(..., min_length=2)
    status: Literal["pending", "draft", "submitted_dgft", "ready", "issued", "verified"]


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=5)
    password: str = Field(..., min_length=6)


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str = Field(..., min_length=2)
    company_name: str = Field(..., min_length=2, max_length=160)
    country_iso2: str = Field(..., min_length=2, max_length=2)
    role: Literal["exporter", "importer", "distributor"] = "exporter"
    dpdp_consent: bool = False

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _check_password_strength(v)


class QuoteAcceptRequest(BaseModel):
    payment_terms: str = Field(default="30% Advance / 70% Irrevocable L/C at Sight")
    order_month: str = Field(default="2026-12")


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_password_strength(v)


class PasswordResetRequest(BaseModel):
    email: str = Field(..., max_length=254)


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_password_strength(v)


class TokenOnly(BaseModel):
    token: str


class AlertCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    kind: Literal["tariff_below", "tariff_above", "market_import_above", "restriction_change"]
    destination_iso2: Iso2Str
    origin_iso2: Iso2Str | None = None
    hs_code: HSCodeStr | None = None
    threshold: float | None = Field(default=None, ge=0, le=1e13)
    channel: Literal["in_app", "email"] = "in_app"

    @field_validator("origin_iso2", "hs_code", mode="after")
    @classmethod
    def _blank_to_none(cls, v):
        return v or None


class InviteRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AcceptInviteRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=600)
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    dpdp_consent: bool = False

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _check_password_strength(v)


class KybDecisionRequest(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=1000)


class OrderReasonRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class OrderResolveRequest(BaseModel):
    outcome: Literal["resume", "cancel"]
    note: str = Field(..., min_length=5, max_length=1000)


class PaymentDeclareRequest(BaseModel):
    amount_usd: float = Field(..., gt=0, le=1e10)
    reference: str = Field(..., min_length=3, max_length=120, description="Bank transfer / LC reference the supplier can match")


class PaymentConfirmRequest(BaseModel):
    received_usd: float = Field(..., gt=0, le=1e10)
