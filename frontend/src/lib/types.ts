export type IncotermType = "EXW" | "FCA" | "FOB" | "CFR" | "CIF" | "DAP" | "DDP";
export type FinancialPerspective =
  | "manufacturer"
  | "exporter"
  | "freight_forwarder"
  | "importer"
  | "distributor"
  | "retailer"
  | "end_customer";
export type DisplayCurrency = "USD" | "INR" | "EUR" | "GBP" | "AED";

export interface CountrySummary {
  iso2: string;
  iso3: string;
  name: string;
  region: string;
  currency: string;
  fx_to_usd: number;
  standard_vat_pct: number;
  is_reexport_hub: boolean;
  customs_disclosure_policy: string;
  ease_of_entry_score: number;
}

export interface HSCodeSummary {
  code: string;
  revision: string;
  chapter: string;
  title: string;
  sector: string;
  default_unit: string;
  cbam_covered: boolean;
  cbam_default_intensity_tco2_per_ton: number;
  india_export_strength_score: number;
}

export interface YearlyTrendPoint {
  period: string;
  total_import_value_usd: number;
  avg_unit_value_usd: number;
  yoy_growth_pct: number;
}

export interface CompetitorExporterRow {
  exporter_iso2: string;
  exporter_name: string;
  export_value_usd: float;
  avg_export_unit_value_usd: number;
  market_share_pct: number;
  yoy_growth_pct: number;
}

type float = number;

export interface ProductIntelligenceResponse {
  hs_code: string;
  title: string;
  sector: string;
  default_unit: string;
  cbam_covered: boolean;
  global_import_value_usd: number;
  avg_global_unit_value_usd: number;
  yearly_trends: YearlyTrendPoint[];
  top_competitor_exporters: CompetitorExporterRow[];
}

export interface OpportunitySignal {
  code: string;
  label: string;
  detail: string;
  severity: "positive" | "caution" | "risk";
}

export interface MarketOpportunityResult {
  country_iso2: string;
  country_name: string;
  region: string;
  import_value_usd: number;
  yoy_growth_pct: number;
  benchmark_unit_value_usd: number;
  mfn_duty_pct: number;
  effective_duty_pct: number;
  agreement_name: string | null;
  agreement_status: string | null;
  cbam_cost_per_unit_usd: number;
  is_reexport_hub: boolean;
  customs_disclosure_policy: string;
  data_status: string;
  source: string;
  source_updated_at: string;
  classification_version: string;
  scores: {
    market_attractiveness: number;
    trade_feasibility: number;
    commercial_profitability_score: number;
    overall_priority_score: number;
    estimated_landed_unit_cost_usd: number;
    benchmark_market_unit_value_usd: number;
    estimated_unit_margin_usd: number;
    estimated_total_profit_usd: number;
    margin_pct: number;
    confidence: "high" | "medium" | "low";
  };
  signals: OpportunitySignal[];
  rationale: string;
}

export interface OpportunitySearchResponse {
  hs_code: string;
  hs_title: string;
  origin_country: string;
  quantity: number;
  results: MarketOpportunityResult[];
  data_disclaimer: string;
}

export interface LandedCostLineItem {
  component: string;
  total_usd: number;
  per_unit_usd: number;
  included_in_incoterm_quote: boolean;
  note: string;
}

export interface LandedCostResponse {
  origin_country: string;
  destination_country: string;
  hs_code: string;
  incoterm: IncotermType;
  perspective: FinancialPerspective;
  display_currency: DisplayCurrency;
  fx_rate_usd_to_display: number;
  quantity: number;
  quoted_price_total_usd: number;
  quoted_price_per_unit_usd: number;
  total_landed_cost_usd: number;
  landed_cost_per_unit_usd: number;
  recoverable_vat_total_usd: number;
  recoverable_vat_per_unit_usd: number;
  cbam_total_usd: number;
  cbam_per_unit_usd: number;
  applicable_duty_pct: number;
  agreement_used: string | null;
  tariff_data_status: string;
  tariff_source: string;
  tariff_retrieved_at: string;
  benchmark_buyer_price_usd: number;
  estimated_gross_spread_total_usd: number;
  estimated_gross_spread_pct: number;
  line_items: LandedCostLineItem[];
  warnings: string[];
}

export interface TariffComparisonItem {
  exporter_iso2: string;
  importer_iso2: string;
  importer_name: string;
  hs_code: string;
  mfn_duty_pct: number;
  preferential_duty_pct: number | null;
  effective_duty_pct: number;
  duty_saving_pct_points: number;
  agreement_id: string | null;
  agreement_name: string | null;
  agreement_status: string | null;
  eligibility_status: string;
  rule_of_origin: string;
  required_certificates: string[];
  ntm_requirements: string[];
  quota_note: string;
  cbam_covered: boolean;
  data_status: string;
  source: string;
  retrieved_at: string;
}

export interface TradeAgreementItem {
  id: string;
  name: string;
  exporter_iso2: string;
  partner_iso2_list: string[];
  status: string;
  effective_date: string;
  summary: string;
  official_reference: string;
}

export interface CompanyProfile {
  id: string;
  name: string;
  country_iso2: string;
  role: string;
  business_type: string;
  hs_codes: string[];
  certifications: string[];
  verification_status: string;
  registry_refs: Record<string, unknown>;
  annual_capacity_units: number;
  estimated_annual_demand_usd: number;
  purchasing_contact: string;
  sanctions_status: string;
  moq_units: number;
  lead_time_days: number;
  risk_score: number;
  dpdp_consent_verified: boolean;
  data_provenance: string;
  last_updated: string;
}

export interface RFQItem {
  id: string;
  buyer_company_id: string;
  buyer_name: string;
  hs_code: string;
  title: string;
  destination_iso2: string;
  quantity: number;
  target_unit_price_usd: number;
  incoterm: IncotermType;
  required_certifications: string[];
  delivery_window_days: number;
  status: string;
}

export interface QuotationItem {
  id: string;
  rfq_id: string;
  supplier_company_id: string;
  supplier_name: string;
  quoted_unit_price_usd: number;
  incoterm: IncotermType;
  lead_time_days: number;
  notes: string;
  status: string;
}

export interface MatchCandidate {
  supplier_id: string;
  supplier_name: string;
  country_iso2: string;
  verification_status: string;
  match_score: number;
  passed_hard_filters: boolean;
  filter_failures: string[];
  factor_breakdown: Record<string, number>;
  estimated_unit_price_usd: number;
  estimated_landed_cost_usd: number;
  lead_time_days: number;
}

export interface TradeOrderItem {
  id: string;
  rfq_id: string | null;
  buyer_company_id: string;
  buyer_name: string;
  supplier_company_id: string;
  supplier_name: string;
  hs_code: string;
  destination_iso2: string;
  quantity: number;
  agreed_unit_price_usd: number;
  incoterm: IncotermType;
  total_contract_value_usd: number;
  payment_terms: string;
  documents_checklist: Record<string, string>;
  status: string;
}

export interface FreightQuoteResponse {
  origin_country: string;
  destination_country: string;
  mode: string;
  total_weight_kg: number;
  estimated_freight_usd: number;
  estimated_transit_time: string;
  quote_type: string;
  source: string;
  valid_until_utc: string;
}

export interface RiskAssessResponse {
  composite_risk_score: number;
  risk_band: string;
  counterparty_risk: number;
  payment_method_risk: number;
  country_entry_risk: number;
  recommendation: string;
}

export interface NegotiationAnalysisResponse {
  hs_code: string;
  destination_iso2: string;
  seller_quoted_unit_price_usd: number;
  buyer_target_unit_price_usd: number;
  market_benchmark_low_usd: number;
  market_benchmark_median_usd: number;
  market_benchmark_high_usd: number;
  suggested_counteroffer_usd: number;
  feasible_overlap: boolean;
  guidance: string;
}

export interface AdvisorQueryResponse {
  question: string;
  answer: string;
  cited_records: Record<string, unknown>[];
  recommended_next_actions: string[];
  grounding_note: string;
}
