export type IncotermType = "EXW" | "FCA" | "FOB" | "CFR" | "CIF" | "DAP" | "DDP";
export type FinancialPerspective =
  | "manufacturer"
  | "exporter"
  | "freight_forwarder"
  | "importer"
  | "distributor"
  | "retailer"
  | "end_customer";

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  api_version: string;
  db_engine: string;
  countries_count: number;
  hs_codes_count: number;
  observations_count: number;
  listings_count: number;
  orders_count: number;
  pending_orders_count: number;
  open_rfqs_count: number;
  last_ingested_at: string | null;
}

export interface CountrySummary {
  iso2: string;
  iso3: string;
  name: string;
  flag_emoji: string;
  region: string;
  subregion: string;
  income_level: string;
  capital_city: string;
  latitude: number | null;
  longitude: number | null;
  currency: string;
  fx_to_usd: number;
  standard_vat_pct: number;
  applied_tariff_mean_pct: number;
  import_gdp_pct: number;
  is_reexport_hub: boolean;
  customs_disclosure_policy: string;
  ease_of_entry_score: number;
  field_sources?: Record<string, { source?: string; url?: string; as_of?: string; year?: number }> | null;
}

export interface CountriesPaginatedResponse {
  items: CountrySummary[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  regions: string[];
}

export interface HSCodeSummary {
  code: string;
  revision: string;
  chapter: string;
  chapter_title: string;
  heading: string;
  title: string;
  sector: string;
  default_unit: string;
  cbam_covered: boolean;
  cbam_default_intensity_tco2_per_ton: number;
  india_export_strength_score: number;
}

export interface ProductsPaginatedResponse {
  items: HSCodeSummary[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  chapters: { chapter: string; title: string; count: number }[];
}

export interface RoleSummary {
  id: string;
  label: string;
  perspective_code: string;
  description: string;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  country_iso2: string;
  flag_emoji: string;
  role: string;
  verification_status: string;
  default_hs_code: string;
  default_destination_iso2: string;
  hs_portfolio: string[];
}

export interface FxRatesResponse {
  base: string;
  rates: Record<string, number>;
  source: string;
  fetched_at: string;
  cached: boolean;
}

export interface ReferenceMetadataResponse {
  incoterms: { code: IncotermType; label: string }[];
  freight_modes: { code: "SEA_FCL" | "SEA_LCL" | "AIR"; label: string }[];
  payment_methods: { code: string; label: string }[];
  marketplace_categories: { id: string; label: string }[];
  report_tabs: { id: string; label: string }[];
  accent_options?: { id: string; label: string; hex: string }[];
  advisor_prompts: { hs_code: string; prompt: string }[];
}

export interface ScoringWeights {
  demand: number;
  growth: number;
  volume: number;
  price: number;
  tariff: number;
  competition: number;
  logistics: number;
  risk: number;
}

export interface OpportunityVerdict {
  verdict: "Strong" | "Watch" | "Avoid";
  headline: string;
  reasons: string[];
  best_incoterm: IncotermType;
  required_documents: string[];
  top_competitors: { iso2: string; name: string; flag: string; share_pct: number; yoy_pct: number }[];
  buyer_segments: string[];
  step_by_step_guide: string[];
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
  flag_emoji: string;
  export_value_usd: number;
  avg_export_unit_value_usd: number;
  market_share_pct: number;
  yoy_growth_pct: number;
}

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

export interface RestrictionNotice {
  level: "embargo" | "sectoral" | "targeted";
  regimes: string[];
  summary: string;
  sources: string[];
}

export interface MarketOpportunityResult {
  origin_import_value_usd?: number | null;
  origin_share_pct?: number | null;
  origin_trade_status?: "reported" | "no_reported_trade" | "not_available";
  restriction?: RestrictionNotice | null;
  country_iso2: string;
  country_iso3: string;
  country_name: string;
  flag_emoji: string;
  region: string;
  import_value_usd: number;
  import_quantity: number;
  net_weight_kg: number;
  quantity_unit: string;
  volume_rank: number;
  value_rank: number;
  high_volume_low_competition: boolean;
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
  source_label?: string;
  source_updated_at: string;
  classification_version: string;
  sparkline: number[];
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
    factor_scores: Record<string, number>;
  };
  signals: OpportunitySignal[];
  verdict: OpportunityVerdict | null;
  rationale: string;
}

export interface OpportunitySearchResponse {
  hs_code: string;
  hs_title: string;
  origin_country: string;
  quantity: number;
  items: MarketOpportunityResult[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  summary: {
    period: string | null;
    total_import_pool_usd: number;
    total_import_quantity: number;
    active_fta_count: number;
    pending_fta_count: number;
    high_vol_low_comp_count: number;
    best_margin_pct: number | null;
    cost_basis?: "user_input" | "comtrade_origin_export_unit_value" | "missing";
    cost_unit_usd?: number | null;
    cost_warning?: string | null;
    benchmark_note?: string;
    origin_data_state?: "loading" | "complete" | "disabled" | "no_data";
    origin_data_note?: string;
    excluded_restricted_countries?: string[];
    origin_restriction?: RestrictionNotice | null;
    top_country: string | null;
    top_country_flag: string | null;
    top_country_iso2: string | null;
    top_score: number;
  };
}

export interface LandedCostRequestPayload {
  origin_country: string;
  destination_country: string;
  hs_code: string;
  quantity: number;
  unit_factory_cost_usd: number;
  unit_weight_kg: number;
  incoterm: IncotermType;
  apply_preferential_fta: boolean;
  include_recoverable_vat: boolean;
  display_currency: string;
  target_buyer_selling_price_usd?: number | null;
  cbam_carbon_price_eur_per_ton?: number;
  verified_emissions_tco2_per_ton?: number | null;
  perspective: FinancialPerspective;
  export_packaging_total_usd?: number | null;
  inland_freight_total_usd?: number | null;
  export_docs_total_usd?: number | null;
  international_freight_total_usd?: number | null;
  insurance_total_usd?: number | null;
  insurance_pct_of_cif?: number;
  insurance_base?: "110_CIF" | "100_CIF" | "CFR";
  destination_clearance_total_usd?: number | null;
  freight_mode?: "SEA_FCL" | "SEA_LCL" | "AIR";
  freight_sensitivity_pct?: number;
  fx_sensitivity_pct?: number;
}

export interface LandedCostLineItem {
  component: string;
  scope: "seller_quote" | "buyer_cost" | "cash_flow_recoverable";
  total_usd: number;
  per_unit_usd: number;
  amount_display: number;
  currency: string;
  included_in_incoterm_quote: boolean;
  method: string;
  source_id: string;
  source_label: string;
  as_of: string;
  note: string;
}

export interface RecoverableVatBlock {
  total_usd: number;
  per_unit_usd: number;
  rate_pct: number;
  recoverable: boolean;
  cash_flow_only: boolean;
  included_in_toggle: boolean;
  source_label: string;
  note: string;
}

export interface SellerSummaryBlock {
  incoterm: IncotermType;
  quote_total_usd: number;
  factory_cost_total_usd: number;
  seller_export_costs_total_usd: number;
  export_logistics_overhead_usd: number;
  buyer_leg_costs_total_usd: number;
  est_profit_usd: number | null;
  est_margin_pct: number | null;
}

export interface LandedCostResponse {
  origin_country: string;
  destination_country: string;
  hs_code: string;
  incoterm: IncotermType;
  perspective: FinancialPerspective;
  display_currency: string;
  fx_rate_usd_to_display: number;
  fx_rate_as_of: string;
  quantity: number;
  quoted_price_total_usd: number;
  quoted_price_per_unit_usd: number;
  total_landed_cost_usd: number;
  landed_cost_per_unit_usd: number;
  recoverable_vat_total_usd: number;
  recoverable_vat_per_unit_usd: number;
  recoverable_vat: RecoverableVatBlock;
  seller_summary: SellerSummaryBlock;
  cbam_total_usd: number;
  cbam_per_unit_usd: number;
  applicable_duty_pct: number;
  agreement_used: string | null;
  tariff_data_status: string;
  tariff_source: string;
  tariff_source_label: string;
  tariff_retrieved_at: string;
  benchmark_buyer_price_usd: number;
  benchmark_price_source: "USER_INPUT" | "UN_COMTRADE_UNIT_VALUE" | "NONE";
  benchmark_price_source_label: string;
  estimated_gross_spread_total_usd: number;
  estimated_gross_spread_pct: number;
  required_documents: string[];
  line_items: LandedCostLineItem[];
  warnings: string[];
}

export interface LandedCostScenariosResponse {
  incoterm_scenarios: {
    incoterm: IncotermType;
    quoted_total_usd: number;
    quoted_per_unit_usd: number;
    landed_total_usd: number;
    landed_per_unit_usd: number;
    duty_usd: number;
    recoverable_vat_usd: number;
  }[];
  destination_ranking: {
    iso2: string;
    name: string;
    flag: string;
    landed_total_usd: number;
    landed_per_unit_usd: number;
    duty_pct: number;
    recoverable_vat_usd: number;
    spread_pct: number;
    agreement: string;
  }[];
}

export interface DataFreshnessItem {
  dataset: string;
  source_id: string;
  as_of: string | null;
  age_days: number | null;
  refresh_every_days: number;
  status: "fresh" | "stale" | "missing";
  reload_with: string;
}

export interface DataSourceItem {
  id: string;
  name: string;
  source_type: string;
  license: string;
  retrieved_at: string;
  status: string;
}

export interface TariffComparisonItem {
  exporter_iso2: string;
  importer_iso2: string;
  importer_name: string;
  flag_emoji: string;
  region: string;
  hs_code: string;
  mfn_duty_pct: number;
  preferential_duty_pct: number | null;
  effective_duty_pct: number;
  duty_saving_pct_points: number;
  agreement_id: string | null;
  agreement_name: string | null;
  agreement_status: string | null;
  effective_from: string;
  eligibility_status: string;
  rule_of_origin: string;
  required_certificates: string[];
  ntm_requirements: string[];
  quota_note: string;
  cbam_covered: boolean;
  data_status: string;
  source: string;
  source_label: string;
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
  registry_refs: Record<string, unknown> | null;
  annual_capacity_units: number;
  estimated_annual_demand_usd: number;
  purchasing_contact: string | null;
  sanctions_status: string | null;
  moq_units: number;
  lead_time_days: number;
  risk_score: number | null;
  dpdp_consent_verified: boolean;
  data_provenance: string;
  last_updated: string;
}

export interface MarketplaceListingItem {
  id: string;
  company_id: string;
  company_name: string;
  listing_type: string;
  category: string;
  subcategory: string;
  title: string;
  description: string;
  hs_code: string | null;
  price_usd: number;
  currency: string;
  unit: string;
  origin_iso2: string;
  origin_name: string;
  origin_flag: string;
  buyer_countries: string[];
  certifications: string[];
  status: string;
  is_demo?: boolean;
}

// Cleaned types file without unused aliases

export interface MarketplaceFacetsResponse {
  total: number;
  categories: { id: string; label: string; count: number }[];
  types: { id: string; count: number }[];
  subcategories: { id: string; count: number }[];
  countries: { iso2: string; count: number }[];
}

export interface MarketplaceListingsResponse {
  items: MarketplaceListingItem[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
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
  valid_until?: string | null;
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
  payment_status?: "unpaid" | "declared" | "part_paid" | "paid";
  payment_reference?: string;
  payment_declared_usd?: number;
  payment_received_usd?: number;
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
  order_month: string;
}

export interface OrdersPaginatedResponse {
  items: TradeOrderItem[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  funnel: { stage: string; count: number }[];
  value_by_month: { month: string; value: number; count: number }[];
}

export interface CountryProfileResponse {
  country: CountrySummary;
  total_imports_usd: number;
  period: string | null;
  top_products: {
    hs_code: string;
    title: string;
    sector: string;
    trade_value_usd: number;
    yoy_growth_pct: number;
    unit_value_usd: number | null;
    period: string;
  }[];
  tariffs: {
    hs_code: string;
    exporter_iso2: string;
    mfn_duty_pct: number;
    preferential_duty_pct: number | null;
    agreement_name: string | null;
    eligibility_status: string;
    quota_note: string;
  }[];
  agreements: {
    id: string;
    name: string;
    exporter_iso2: string;
    status: string;
    effective_date: string;
    summary: string;
  }[];
  trade_partners: {
    iso2: string;
    name: string;
    flag_emoji: string;
    export_value_usd: number;
    hs_code: string;
  }[];
  risks: { id: string; severity: string; title: string; summary: string; source: string; published_at: string }[];
  news: { id: string; severity: string; title: string; summary: string; source: string; published_at: string }[];
}

export interface RegionSummary {
  id: string;
  name: string;
  country_count: number;
  avg_tariff_pct: number;
}

export interface RegionProfileResponse {
  region_id: string;
  name: string;
  country_count: number;
  total_imports_usd: number;
  period: string | null;
  countries: {
    iso2: string;
    name: string;
    flag_emoji: string;
    currency: string;
    applied_tariff_mean_pct: number;
    ease_of_entry_score: number;
  }[];
  top_products: { hs_code: string; title: string; trade_value_usd: number }[];
  agreements: { id: string; name: string; status: string; effective_date: string; summary: string }[];
}

export interface ReportDataResponse {
  report_type: string;
  hs_code: string;
  hs_title: string;
  origin: string;
  currency: string;
  fx_rate: number;
  period_range: string[];
  demand_trend_line: { period: string; import_value: number; avg_unit_value: number }[];
  import_pool_area: { period: string; regions: Record<string, number> }[];
  top_destination_bar: { iso2: string; country: string; flag: string; import_value: number; import_quantity: number; score: number }[];
  yoy_growth_heatmap: { country: string; iso2: string; period: string; yoy_pct: number }[];
  yoy_region_heatmap: { region: string; period: string; yoy_pct: number }[];
  product_country_heatmap: { hs_code: string; hs_title: string; iso2: string; country: string; import_value_m: number }[];
  tariff_country_heatmap: { iso2: string; country: string; mfn_pct: number; effective_pct: number; saving_pts: number; vat_pct: number }[];
  margin_heatmap: { iso2: string; country: string; FOB: number; CIF: number; DDP: number }[];
  seasonality_heatmap: { iso2: string; country: string; quarter: string; index_pct: number }[];
  treemap_chapters: { chapter: string; value: number; hs_count: number }[];
  sankey_routes: { nodes: { name: string }[]; links: { source: string; target: string; value: number }[] };
  radar_scoring: { indicators: { name: string; max: number }[]; series: { country: string; iso2: string; values: number[] }[] };
  competitor_share_donut: { iso2: string; name: string; export_value: number; share_pct: number; yoy_pct: number }[];
  unit_price_scatter: { iso2: string; country: string; import_value_m: number; unit_value: number; yoy_pct: number }[];
  duty_vs_margin_bubble: { iso2: string; country: string; duty_pct: number; margin_pct: number; import_value_m: number; agreement: string }[];
  fta_coverage_by_region: { region: string; in_force: number; pending: number; mfn_only: number }[];
  landed_cost_stacked_bar: { country: string; iso2: string; factory: number; freight: number; insurance: number; duty_cbam: number; margin: number }[];
  marketplace_by_category: { category: string; count: number }[];
  order_status_funnel: { stage: string; count: number }[];
  orders_over_time: { month: string; value: number; count: number }[];
}

export interface TradeSchemeItem {
  id: string;
  country_iso2: string;
  hs_chapter: string;
  perspective: string;
  kind: string;
  title: string;
  summary: string;
  benefit_value: string;
  eligibility: string;
  official_url: string;
  source: string;
}

export interface PerspectiveBriefResponse {
  perspective: FinancialPerspective;
  headline: string;
  subheadline: string;
  product_description: string;
  demand_summary: string;
  recommended_charts: string[];
  tailored_kpis: { label: string; value_usd?: number; value_num?: number; unit?: string; text?: string; sub: string }[];
  next_best_actions: { title: string; priority: string; context: string }[];
  schemes_and_incentives: TradeSchemeItem[];
  grants_and_sponsorships: TradeSchemeItem[];
  operational_problems: TradeSchemeItem[];
}

export interface UserPreferenceItem {
  tenant_id: string;
  theme: "light" | "dark";
  accent: "teal" | "indigo" | "emerald" | "amber" | "slate";
  density: "comfortable" | "compact";
  default_hs_code: string;
  default_currency: string;
}

export interface SavedReportItem {
  id: string;
  tenant_id: string;
  name: string;
  description: string;
  config_json: {
    subTab?: string;
    colorScale?: string;
    hsCode?: string;
    origin?: string;
    widgets?: { id: string; title: string; w: number; order: number }[];
  };
  share_token: string;
  is_shared: boolean;
  created_at: string;
}

export interface IntegrationItem {
  id: string;
  kind: "api_key" | "webhook" | "scheduled_report" | "google_sheets" | "outlook";
  name: string;
  target: string;
  schedule_cron: string;
  secret_prefix: string;
  enabled: boolean;
  config_json: Record<string, string>;
  created_at: string;
  last_triggered_at: string | null;
}

export interface OnDemandIngestionResponse {
  hs_code: string;
  freshness_status: string;
  existing_observations: number;
  last_updated: string | null;
  records_ingested: number;
  tariffs_refreshed: number;
  providers_called?: number;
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

export interface CacheTelemetry {
  backend: string;
  connected: boolean;
  hits: number;
  misses: number;
  cached_keys: number;
  ttl_seconds: number;
}

export interface IngestionJobItem {
  id: string;
  hs_code: string;
  origin_iso2: string;
  destination_iso2: string;
  status: "pending" | "running" | "completed" | "failed";
  attempts: number;
  records_ingested: number;
  error_message: string;
  started_at: string;
  finished_at: string | null;
}

export interface IngestionJobsResponse {
  cache: CacheTelemetry;
  items: IngestionJobItem[];
}

export interface ReadinessResponse {
  status: string;
  database: { connected: boolean; engine: string };
  cache: CacheTelemetry;
  storage: { backend: string; writable: boolean; path: string };
  ingestion_jobs: { total: number; active: number; failed: number };
  auth_mode: string;
}

export interface DocumentVaultItem {
  id: string;
  tenant_id: string;
  resource_type: string;
  resource_id: string;
  doc_category: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256_hex: string;
  storage_backend: string;
  uploaded_by_user_id: string;
  created_at: string;
  signed_download_path: string;
}

export interface AuthSessionUser {
  id: string;
  email: string;
  full_name: string;
  org_id: string;
  role: string;
}

export interface AccountStatus {
  user_id: string;
  org_id: string;
  role: string;
  auth_mode: string;
  email: string | null;
  full_name: string | null;
  email_verified: boolean;
  company_name: string | null;
  company_country: string | null;
  verification_status: string | null;
  can_transact: boolean;
}

export interface AuthLoginResponse {
  access_token: string;
  token_type: string;
  user: AuthSessionUser;
}

export interface WebhookDeliveryItem {
  id: string;
  integration_id: string;
  event_type: string;
  target_url: string;
  signature_header: string;
  delivery_status: string;
  http_status: number;
  response_snippet: string;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string;
  actor_org_id: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface QuoteAcceptResponse {
  order_id: string;
  rfq_id: string;
  quote_id: string;
  status: string;
  total_contract_value_usd: number;
  webhook_deliveries: Record<string, unknown>[];
}


export interface AlertRuleItem {
  id: string;
  name: string;
  kind: "tariff_below" | "tariff_above" | "market_import_above" | "restriction_change";
  description: string;
  hs_code: string | null;
  origin_iso2: string | null;
  destination_iso2: string;
  threshold: number | null;
  channel: "in_app" | "email";
  is_active: boolean;
  triggered: boolean;
  current_value: number | string | null;
  detail: string | null;
  checked_at: string | null;
}

export interface TradeOutlook {
  hs_code: string;
  destination: string;
  history: { year: number; value_usd: number; weight_kg: number }[];
  projection: { year: number; value_usd: number; low_usd: number; high_usd: number }[];
  projection_method: string | null;
  projection_confidence: "none" | "low" | "medium";
  top_suppliers: { iso2: string; name: string; flag: string; value_usd: number; share_pct: number }[];
  source: string;
}

export interface KybSnapshot {
  company_id: string;
  company_name: string;
  country_iso2: string;
  status: string;
  documents: { id: string; category: string; filename: string; size_bytes: number; sha256: string }[];
  required: string[];
  last_decision: { outcome: string; note: string; at: string } | null;
  valid_until?: string | null;
  expired?: boolean;
  sanctions_hits?: { listed_name: string; list: string; programs: string; score: number; exact: boolean }[];
  sanctions_note?: string;
  screening_active?: boolean;
}

export interface RouteOptions {
  origin: { iso2: string; name: string; landlocked: boolean };
  destination: { iso2: string; name: string; landlocked: boolean };
  great_circle_km: number;
  options: {
    mode: string;
    label: string;
    available: boolean;
    distance_km: number | null;
    transit_days: { min: number; max: number } | null;
    notes: string[];
    benchmark: { rate_per_kg_usd: number; min_charge_usd: number; source: string } | null;
  }[];
  method: string;
}
