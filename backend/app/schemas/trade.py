from typing import Literal
from pydantic import BaseModel, Field

IncotermType = Literal["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
FinancialPerspective = Literal[
    "manufacturer", "exporter", "importer", "distributor", "retailer"
]


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    seeded_countries: int
    seeded_hs_codes: int
    seeded_observations: int


class CountrySummary(BaseModel):
    iso2: str
    iso3: str
    name: str
    region: str
    currency: str
    fx_to_usd: float
    standard_vat_pct: float
    is_reexport_hub: bool
    customs_disclosure_policy: str
    ease_of_entry_score: float


class HSCodeSummary(BaseModel):
    code: str
    revision: str
    chapter: str
    title: str
    sector: str
    default_unit: str
    cbam_covered: bool
    cbam_default_intensity_tco2_per_ton: float
    india_export_strength_score: float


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


class OpportunitySearchRequest(BaseModel):
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    hs_code: str = Field(..., description="6-digit HS code, e.g. 850152")
    quantity: int = Field(default=1000, ge=1)
    exporter_unit_price_usd: float | None = Field(default=None, gt=0)
    target_markets: list[str] | None = Field(default=None)
    apply_preferential_fta: bool = True
    verified_cbam_intensity_tco2_per_ton: float | None = Field(default=None, ge=0)
    perspective: FinancialPerspective = "exporter"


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


class OpportunitySignal(BaseModel):
    code: str
    label: str
    detail: str
    severity: Literal["positive", "caution", "risk"]


class MarketOpportunityResult(BaseModel):
    country_iso2: str
    country_name: str
    region: str
    import_value_usd: float
    yoy_growth_pct: float
    benchmark_unit_value_usd: float
    mfn_duty_pct: float
    effective_duty_pct: float
    agreement_name: str | None
    agreement_status: str | None
    cbam_cost_per_unit_usd: float
    is_reexport_hub: bool
    customs_disclosure_policy: str
    scores: OpportunityScoreBreakdown
    signals: list[OpportunitySignal]
    rationale: str


class OpportunitySearchResponse(BaseModel):
    hs_code: str
    hs_title: str
    origin_country: str
    quantity: int
    results: list[MarketOpportunityResult]
    data_disclaimer: str


class LandedCostRequest(BaseModel):
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    destination_country: str = Field(default="DE", min_length=2, max_length=2)
    hs_code: str = Field(default="850152")
    quantity: int = Field(default=1000, ge=1)
    unit_factory_cost_usd: float = Field(default=120.0, gt=0)
    unit_weight_kg: float = Field(default=18.0, gt=0)
    incoterm: IncotermType = "CIF"
    apply_preferential_fta: bool = True
    include_recoverable_vat: bool = False
    target_buyer_selling_price_usd: float | None = Field(default=None, gt=0)
    cbam_carbon_price_eur_per_ton: float = Field(default=75.0, ge=0)
    verified_emissions_tco2_per_ton: float | None = Field(default=None, ge=0)
    perspective: FinancialPerspective = "exporter"
    export_packaging_total_usd: float | None = Field(default=None, ge=0)
    inland_freight_total_usd: float | None = Field(default=None, ge=0)
    export_docs_total_usd: float | None = Field(default=None, ge=0)
    international_freight_total_usd: float | None = Field(default=None, ge=0)
    insurance_pct_of_cif: float = Field(default=0.5, ge=0, le=5)
    destination_clearance_total_usd: float | None = Field(default=None, ge=0)


class LandedCostLineItem(BaseModel):
    component: str
    total_usd: float
    per_unit_usd: float
    included_in_incoterm_quote: bool
    note: str


class LandedCostResponse(BaseModel):
    origin_country: str
    destination_country: str
    hs_code: str
    incoterm: IncotermType
    perspective: FinancialPerspective
    quantity: int
    quoted_price_total_usd: float
    quoted_price_per_unit_usd: float
    total_landed_cost_usd: float
    landed_cost_per_unit_usd: float
    recoverable_vat_total_usd: float
    recoverable_vat_per_unit_usd: float
    cbam_total_usd: float
    cbam_per_unit_usd: float
    applicable_duty_pct: float
    agreement_used: str | None
    benchmark_buyer_price_usd: float
    estimated_gross_spread_total_usd: float
    estimated_gross_spread_pct: float
    line_items: list[LandedCostLineItem]
    warnings: list[str]


class TariffComparisonItem(BaseModel):
    exporter_iso2: str
    importer_iso2: str
    importer_name: str
    hs_code: str
    mfn_duty_pct: float
    preferential_duty_pct: float | None
    effective_duty_pct: float
    duty_saving_pct_points: float
    agreement_id: str | None
    agreement_name: str | None
    agreement_status: str | None
    eligibility_status: str
    rule_of_origin: str
    required_certificates: list[str]
    ntm_requirements: list[str]
    cbam_covered: bool


class CompanyProfile(BaseModel):
    id: str
    name: str
    country_iso2: str
    role: str
    business_type: str
    hs_codes: list[str]
    certifications: list[str]
    verification_status: str
    registry_refs: dict
    annual_capacity_units: int
    moq_units: int
    lead_time_days: int
    risk_score: float
    dpdp_consent_verified: bool
    data_provenance: str


class RFQCreateRequest(BaseModel):
    buyer_company_id: str
    hs_code: str
    title: str
    destination_iso2: str
    quantity: int = Field(gt=0)
    target_unit_price_usd: float = Field(gt=0)
    incoterm: IncotermType = "CIF"
    required_certifications: list[str] = Field(default_factory=list)
    delivery_window_days: int = Field(default=45, gt=0)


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
    hs_code: str
    destination_iso2: str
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
    question: str = Field(..., min_length=3)
    origin_country: str = Field(default="IN", min_length=2, max_length=2)
    hs_code: str | None = None


class AdvisorQueryResponse(BaseModel):
    question: str
    answer: str
    cited_records: list[dict]
    recommended_next_actions: list[str]
    grounding_note: str
