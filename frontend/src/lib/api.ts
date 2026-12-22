import type {
  AdvisorQueryResponse,
  AuditLogItem,
  AuthLoginResponse,
  AccountStatus,
  AlertRuleItem,
  TradeOutlook,
  KybSnapshot,
  RouteOptions,
  CompanyProfile,
  CountriesPaginatedResponse,
  CountryProfileResponse,
  DataFreshnessItem,
  DataSourceItem,
  DocumentVaultItem,
  FinancialPerspective,
  FreightQuoteResponse,
  FxRatesResponse,
  HealthResponse,
  HSCodeSummary,
  IncotermType,
  IngestionJobsResponse,
  IntegrationItem,
  LandedCostRequestPayload,
  LandedCostResponse,
  LandedCostScenariosResponse,
  MarketOpportunityResult,
  MarketplaceFacetsResponse,
  MarketplaceListingsResponse,
  MatchCandidate,
  NegotiationAnalysisResponse,
  OnDemandIngestionResponse,
  OpportunitySearchResponse,
  OpportunityVerdict,
  OrdersPaginatedResponse,
  OrganizationSummary,
  PerspectiveBriefResponse,
  ProductIntelligenceResponse,
  ProductsPaginatedResponse,
  QuotationItem,
  QuoteAcceptResponse,
  ReadinessResponse,
  ReferenceMetadataResponse,
  RegionProfileResponse,
  RegionSummary,
  ReportDataResponse,
  RFQItem,
  RiskAssessResponse,
  RoleSummary,
  SavedReportItem,
  ScoringWeights,
  TariffComparisonItem,
  TradeAgreementItem,
  UserPreferenceItem,
  WebhookDeliveryItem,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";
const ROOT_HEALTH = "/api/health";

let activeActorHeaders: Record<string, string> = {
  "X-User-Id": "demo_user",
  "X-Org-Id": "comp_in_kovai_motors",
  "X-Role": "exporter",
};

let activeBearerToken: string | null = null;

export function setActorContext(orgId: string, role: string, userId = "demo_user") {
  activeActorHeaders = {
    "X-User-Id": userId,
    "X-Org-Id": orgId,
    "X-Role": role,
  };
}

const TOKEN_KEY = "tb.session";

export function setBearerToken(token: string | null) {
  activeBearerToken = token;
  // sessionStorage: survives reloads but not closing the tab, and is never sent anywhere except the API.
  if (typeof window !== "undefined") {
    try {
      if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
      else window.sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage may be unavailable (private mode) */
    }
  }
}

export function getStoredBearerToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export const SESSION_EXPIRED_EVENT = "tb:session-expired";

export const API_FAILURE_EVENT = "tb:api-failure";
export type ApiFailureDetail = { feature: string; reason: string; ok: boolean };

function featureOf(path: string): string {
  const seg = path.replace(/^\/api\/v1/, "").split("?")[0].split("/").filter(Boolean)[0] ?? "api";
  return seg.replace(/[-_]/g, " ");
}
function reportApiFailure(path: string, reason: string) {
  if (typeof window !== "undefined")
    window.dispatchEvent(new CustomEvent<ApiFailureDetail>(API_FAILURE_EVENT, { detail: { feature: featureOf(path), reason, ok: false } }));
}
function reportApiSuccess(path: string) {
  if (typeof window !== "undefined")
    window.dispatchEvent(new CustomEvent<ApiFailureDetail>(API_FAILURE_EVENT, { detail: { feature: featureOf(path), reason: "", ok: true } }));
}

export class ApiError extends Error {
  status: number;
  /** Per-field messages from a 422, keyed by the API field name (e.g. target_unit_price_usd). */
  fields: Record<string, string>;
  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
    this.name = "ApiError";
  }
}

function fieldErrorsFrom(body: string): Record<string, string> {
  try {
    const d = (JSON.parse(body) as { detail?: unknown }).detail;
    if (!Array.isArray(d)) return {};
    const out: Record<string, string> = {};
    for (const e of d as { loc?: unknown[]; msg?: string }[]) {
      const field = Array.isArray(e.loc) ? String(e.loc[e.loc.length - 1] ?? "") : "";
      if (field && field !== "body" && !(field in out)) out[field] = (e.msg ?? "invalid value").replace(/^Value error, /, "");
    }
    return out;
  } catch {
    return {};
  }
}

/** Field messages from any thrown error (empty when it was not a validation error). */
export function fieldErrorsOf(err: unknown): Record<string, string> {
  return err instanceof ApiError ? err.fields : {};
}

/** Turn FastAPI error bodies (string detail or 422 validation arrays) into one readable sentence. */
function friendlyDetail(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    const d = parsed.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((e: { loc?: unknown[]; msg?: string }) => {
          const field = Array.isArray(e.loc) ? String(e.loc[e.loc.length - 1] ?? "") : "";
          const msg = (e.msg ?? "invalid value").replace(/^Value error, /, "");
          return field && field !== "body" ? `${field.replace(/_/g, " ")}: ${msg}` : msg;
        })
        .join("; ");
    }
  } catch {
    /* not JSON */
  }
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  if (status >= 500) return "The server had a problem. Please try again shortly.";
  return body.slice(0, 200) || `Request failed (${status})`;
}

async function request<T>(path: string, init?: RequestInit, absolute = false): Promise<T> {
  const url = absolute ? path : `${API_BASE}${path}`;
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...activeActorHeaders,
    ...(activeBearerToken ? { Authorization: `Bearer ${activeBearerToken}` } : {}),
    ...((init?.headers as Record<string, string>) ?? {}),
  };
  let res: Response;
  const startedAt = Date.now();
  try {
    res = await fetch(url, { ...init, headers });
  } catch (err) {
    reportApiFailure(path, "unreachable");
    throw err;
  }
  if (res.status === 401 && activeBearerToken && !path.startsWith("/auth/login")) {
    if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  }
  if (res.status >= 500) reportApiFailure(path, String(res.status));
  else if (Date.now() - startedAt > 15_000) reportApiFailure(path, "slow");
  else reportApiSuccess(path);
  if (!res.ok) {
    const body = await res.text();
    throw new ApiError(res.status, friendlyDetail(res.status, body), res.status === 422 ? fieldErrorsFrom(body) : {});
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthResponse>(ROOT_HEALTH, undefined, true),
  getReadiness: () => request<ReadinessResponse>("/api/health/ready", undefined, true),
  issueAuthToken: (payload: { user_id?: string; org_id: string; role: string }) => {
    const qs = new URLSearchParams({
      user_id: payload.user_id ?? "demo_user",
      org_id: payload.org_id,
      role: payload.role,
    });
    return request<{ access_token: string; token_type: string }>(`/auth/token?${qs.toString()}`, {
      method: "POST",
    });
  },
  loginAccount: (payload: { email: string; password: string }) =>
    request<AuthLoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  acceptInvitation: (payload: { token: string; password: string; full_name: string; dpdp_consent: boolean }) =>
    request<AuthLoginResponse>("/auth/accept-invitation", { method: "POST", body: JSON.stringify(payload) }),
  listTeam: () => request<{ id: string; email: string; full_name: string; role: string; is_active: boolean; email_verified: boolean }[]>("/team"),
  inviteTeammate: (email: string) =>
    request<{ invited: string; email_sent: boolean; dev_link?: string }>("/team/invitations", { method: "POST", body: JSON.stringify({ email }) }),
  removeTeammate: (id: string) => request<{ removed: string }>(`/team/${encodeURIComponent(id)}`, { method: "DELETE" }),
  registerAccount: (payload: {
    email: string;
    password: string;
    full_name: string;
    company_name: string;
    country_iso2: string;
    role: string;
    dpdp_consent: boolean;
  }) =>
    request<AuthLoginResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTradeOutlook: (hs_code: string, destination: string) =>
    request<TradeOutlook>(`/trade/outlook?hs_code=${encodeURIComponent(hs_code)}&destination=${encodeURIComponent(destination)}`),
  listAlerts: () => request<AlertRuleItem[]>("/alerts"),
  evaluateAlerts: () => request<{ evaluated: number; newly_triggered: number }>("/alerts/evaluate", { method: "POST" }),
  createAlert: (payload: {
    name: string;
    kind: AlertRuleItem["kind"];
    destination_iso2: string;
    origin_iso2?: string;
    hs_code?: string;
    threshold?: number;
    channel: "in_app" | "email";
  }) => request<AlertRuleItem>("/alerts", { method: "POST", body: JSON.stringify(payload) }),
  deleteAlert: (id: string) => request<{ ok: boolean }>(`/alerts/${id}`, { method: "DELETE" }),
  refreshSession: () => request<AuthLoginResponse>("/auth/refresh", { method: "POST" }),
  logoutSession: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  getAccount: () => request<AccountStatus>("/auth/me"),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    request<AuthLoginResponse>("/auth/change-password", { method: "POST", body: JSON.stringify(payload) }),
  requestPasswordReset: (email: string) =>
    request<{ ok: boolean; message: string }>("/auth/password-reset/request", { method: "POST", body: JSON.stringify({ email }) }),
  confirmPasswordReset: (token: string, new_password: string) =>
    request<{ ok: boolean }>("/auth/password-reset/confirm", { method: "POST", body: JSON.stringify({ token, new_password }) }),
  verifyEmail: (token: string) =>
    request<{ ok: boolean }>("/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) }),
  getProducts: (params?: { search?: string; chapter?: string; page?: number; pageSize?: number }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.chapter) qs.set("chapter", params.chapter);
    qs.set("page", String(params?.page ?? 1));
    qs.set("pageSize", String(params?.pageSize ?? 6000));
    return request<ProductsPaginatedResponse>(`/products?${qs.toString()}`);
  },
  getProductByCode: (code: string) =>
    request<HSCodeSummary>(`/products/by-code/${encodeURIComponent(code)}`),
  getDataSources: () => request<DataSourceItem[]>("/data-sources"),
  getDataFreshness: () => request<{ items: DataFreshnessItem[]; stale: string[] }>("/data-freshness"),
  getCountries: (params?: { search?: string; region?: string; page?: number; pageSize?: number }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.region) qs.set("region", params.region);
    qs.set("page", String(params?.page ?? 1));
    qs.set("pageSize", String(params?.pageSize ?? 300));
    return request<CountriesPaginatedResponse>(`/countries?${qs.toString()}`);
  },
  getCountryProfile: (iso2: string) =>
    request<CountryProfileResponse>(`/countries/${encodeURIComponent(iso2)}`),
  getRegions: () => request<RegionSummary[]>("/regions"),
  getRegionProfile: (id: string) =>
    request<RegionProfileResponse>(`/regions/${encodeURIComponent(id)}`),
  getRoles: () => request<RoleSummary[]>("/roles"),
  getOrganizations: () => request<OrganizationSummary[]>("/organizations"),
  getReferenceMetadata: (params?: { hs_code?: string; origin?: string; org_id?: string; perspective?: string }) => {
    const qs = new URLSearchParams();
    if (params?.hs_code) qs.set("hs_code", params.hs_code);
    if (params?.origin) qs.set("origin", params.origin);
    if (params?.org_id) qs.set("org_id", params.org_id);
    if (params?.perspective) qs.set("perspective", params.perspective);
    const q = qs.toString();
    return request<ReferenceMetadataResponse>(q ? `/reference/metadata?${q}` : "/reference/metadata");
  },
  getFxRates: (refresh = false) => request<FxRatesResponse>(`/fx/rates?refresh=${refresh}`),

  getProductIntelligence: (hsCode: string) =>
    request<ProductIntelligenceResponse>(`/products/${encodeURIComponent(hsCode)}/intelligence`),
  searchOpportunities: (payload: {
    origin_country: string;
    hs_code: string;
    quantity: number;
    exporter_unit_price_usd?: number;
    unit_weight_kg?: number;
    min_market_import_usd?: number;
    price_outlier_factor?: number;
    search?: string;
    fta_only?: boolean;
    apply_preferential_fta?: boolean;
    verified_cbam_intensity_tco2_per_ton?: number | null;
    perspective?: FinancialPerspective;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    page?: number;
    pageSize?: number;
    weights?: ScoringWeights;
    volume_focus?: boolean;
  }) =>
    request<OpportunitySearchResponse>("/opportunities/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getCountryVerdict: (params: { hs_code: string; origin: string; destination: string; perspective: FinancialPerspective }) => {
    const qs = new URLSearchParams(params);
    return request<{
      has_comtrade_flow: boolean;
      market?: MarketOpportunityResult;
      country?: { iso2: string; name: string; flag_emoji: string; region: string; currency: string; applied_tariff_mean_pct: number; standard_vat_pct: number; ease_of_entry_score: number };
      landed_cost_preview?: LandedCostResponse;
      verdict: OpportunityVerdict;
    }>(`/opportunities/verdict?${qs.toString()}`);
  },

  getPerspectiveBrief: (perspective: FinancialPerspective, params: { hs_code: string; origin: string; destination?: string }) => {
    const qs = new URLSearchParams({ hs_code: params.hs_code, origin: params.origin });
    if (params.destination) qs.set("destination", params.destination);
    return request<PerspectiveBriefResponse>(`/perspectives/${encodeURIComponent(perspective)}/brief?${qs.toString()}`);
  },

  triggerOnDemandIngestion: (params: { hs_code: string; origin: string; destination?: string; force_refresh?: boolean }) => {
    const qs = new URLSearchParams({ hs_code: params.hs_code, origin: params.origin, force_refresh: String(Boolean(params.force_refresh)) });
    if (params.destination) qs.set("destination", params.destination);
    return request<OnDemandIngestionResponse>(`/ingestion/on-demand?${qs.toString()}`, { method: "POST" });
  },

  getReport: (
    type: string,
    params: { hs: string; origin: string; destination?: string; from: string; to: string; currency: string }
  ) => {
    const qs = new URLSearchParams({
      hs: params.hs,
      origin: params.origin,
      from: params.from,
      to: params.to,
      currency: params.currency,
    });
    if (params.destination) qs.set("destination", params.destination);
    return request<ReportDataResponse>(`/reports/${encodeURIComponent(type)}?${qs.toString()}`);
  },
  getSavedReports: () => request<SavedReportItem[]>("/reports/saved"),
  createSavedReport: (payload: { name: string; description: string; config_json: Record<string, unknown>; is_shared: boolean }) =>
    request<{ id: string; name: string; share_token: string; config_json: Record<string, unknown> }>("/reports/saved", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSavedReport: (id: string) => request<{ deleted: string }>(`/reports/saved/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getSharedReport: (token: string) => request<SavedReportItem>(`/reports/shared/${encodeURIComponent(token)}`),

  calculateLandedCost: (payload: LandedCostRequestPayload) =>
    request<LandedCostResponse>("/landed-cost", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  calculateLandedCostScenarios: (payload: LandedCostRequestPayload) =>
    request<LandedCostScenariosResponse>("/landed-cost/scenarios", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  compareTariffs: (hsCode: string, origin = "IN", applyFta = true) =>
    request<TariffComparisonItem[]>(
      `/tariffs/compare?hs_code=${encodeURIComponent(hsCode)}&origin=${encodeURIComponent(origin)}&apply_preferential_fta=${applyFta}`
    ),
  getAgreements: () => request<TradeAgreementItem[]>("/agreements"),

  getMarketplaceFacets: () => request<MarketplaceFacetsResponse>("/marketplace/facets"),
  getMarketplaceListings: (params?: {
    type?: string;
    category?: string;
    subcategory?: string;
    country?: string;
    search?: string;
    page?: number;
    pageSize?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.type) qs.set("type", params.type);
    if (params?.category) qs.set("category", params.category);
    if (params?.subcategory) qs.set("subcategory", params.subcategory);
    if (params?.country) qs.set("country", params.country);
    if (params?.search) qs.set("search", params.search);
    qs.set("page", String(params?.page ?? 1));
    qs.set("pageSize", String(params?.pageSize ?? 12));
    return request<MarketplaceListingsResponse>(`/marketplace/listings?${qs.toString()}`);
  },
  createMarketplaceListing: (payload: {
    company_id: string;
    listing_type: "offer" | "demand";
    category: "physical_goods" | "digital_exports" | "services" | "other";
    subcategory: string;
    title: string;
    description: string;
    hs_code?: string | null;
    price_usd: number;
    currency: string;
    unit: string;
    buyer_countries: string[];
    certifications: string[];
  }) =>
    request<{ id: string; status: string }>("/marketplace/listings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getCompanies: (role?: string) =>
    request<CompanyProfile[]>(role ? `/companies?role=${encodeURIComponent(role)}` : "/companies"),
  registerCompany: (payload: {
    name: string;
    country_iso2: string;
    role: "exporter" | "importer" | "distributor" | "hybrid" | "institutional";
    business_type: string;
    hs_codes: string[];
    certifications: string[];
    iec_or_reg_id: string;
    gstin_or_tax_id: string;
    dpdp_consent_verified: boolean;
  }) =>
    request<CompanyProfile>("/companies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyCompany: (companyId: string) =>
    request<{ company_id: string; verification_status: string }>(`/companies/${companyId}/verify`, {
      method: "POST",
    }),
  getRfqs: (hsCode?: string) =>
    request<RFQItem[]>(hsCode ? `/rfqs?hs_code=${encodeURIComponent(hsCode)}` : "/rfqs"),
  createRfq: (payload: {
    buyer_company_id: string;
    hs_code: string;
    title: string;
    destination_iso2: string;
    quantity: number;
    target_unit_price_usd: number;
    incoterm: IncotermType;
    required_certifications: string[];
  }) =>
    request<{ id: string; status: string; title: string }>("/rfqs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRfqQuotes: (rfqId: string) => request<QuotationItem[]>(`/rfqs/${rfqId}/quotes`),
  submitQuote: (payload: {
    rfq_id: string;
    supplier_company_id: string;
    quoted_unit_price_usd: number;
    confidential_floor_price_usd?: number;
    incoterm: IncotermType;
    lead_time_days: number;
    notes: string;
  }) =>
    request<{ id: string; rfq_id: string; status: string }>("/quotes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRfqMatches: (rfqId: string) => request<MatchCandidate[]>(`/rfqs/${rfqId}/matches`),
  acceptQuotation: (quoteId: string, payload?: { payment_terms?: string; order_month?: string }) =>
    request<QuoteAcceptResponse>(`/quotes/${encodeURIComponent(quoteId)}/accept`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),

  listOrders: (params?: { page?: number; pageSize?: number; currency?: string }) => {
    const qs = new URLSearchParams({
      page: String(params?.page ?? 1),
      pageSize: String(params?.pageSize ?? 20),
      currency: params?.currency ?? "USD",
    });
    return request<OrdersPaginatedResponse>(`/orders?${qs.toString()}`);
  },
  createOrder: (payload: {
    rfq_id?: string | null;
    buyer_company_id: string;
    supplier_company_id: string;
    hs_code: string;
    destination_iso2: string;
    quantity: number;
    agreed_unit_price_usd: number;
    incoterm: IncotermType;
    payment_terms: string;
  }) =>
    request<{ id: string; total_contract_value_usd: number; status: string }>("/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateOrderStatus: (orderId: string, status: "po_issued" | "coo_in_progress" | "shipped" | "completed") =>
    request<{ id: string; status: string }>(`/orders/${encodeURIComponent(orderId)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  updateOrderDocument: (
    orderId: string,
    document_name: string,
    status: "pending" | "draft" | "submitted_dgft" | "ready" | "issued" | "verified"
  ) =>
    request<{ id: string; documents_checklist: Record<string, string> }>(
      `/orders/${encodeURIComponent(orderId)}/documents`,
      {
        method: "POST",
        body: JSON.stringify({ document_name, status }),
      }
    ),
  estimateFreight: (payload: {
    origin_country: string;
    destination_country: string;
    total_weight_kg: number;
    mode: "SEA_FCL" | "SEA_LCL" | "AIR";
  }) =>
    request<FreightQuoteResponse>("/freight/quotes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  assessRisk: (payload: {
    company_id?: string;
    destination_country: string;
    transaction_value_usd: number;
    payment_method: "LC" | "TT_ADVANCE" | "OPEN_ACCOUNT" | "CAD";
  }) =>
    request<RiskAssessResponse>("/risk/assess", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeNegotiation: (payload: {
    hs_code: string;
    destination_iso2: string;
    seller_quoted_unit_price_usd: number;
    buyer_target_unit_price_usd: number;
    confidential_seller_floor_usd?: number;
  }) =>
    request<NegotiationAnalysisResponse>("/negotiation/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  askAdvisor: (payload: { question: string; origin_country: string; hs_code?: string; perspective?: FinancialPerspective; org_id?: string }) =>
    request<AdvisorQueryResponse>("/advisor/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPreferences: () => request<UserPreferenceItem>("/preferences"),
  updatePreferences: (payload: UserPreferenceItem) =>
    request<UserPreferenceItem>("/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listIntegrations: () => request<IntegrationItem[]>("/integrations"),
  createIntegration: (payload: { kind: string; name: string; target?: string; schedule_cron?: string; config_json?: Record<string, unknown> }) =>
    request<{ id: string; kind: string; name: string; secret_once: string | null; secret_prefix: string; config_json: Record<string, string> }>("/integrations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteIntegration: (id: string) =>
    request<{ deleted: string }>(`/integrations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  testIntegration: (id: string) =>
    request<{ id: string; kind: string; status: string; triggered_at: string; signature_header?: string; preview: Record<string, string> }>(`/integrations/${encodeURIComponent(id)}/test`, { method: "POST" }),
  listWebhookDeliveries: () => request<WebhookDeliveryItem[]>("/integrations/deliveries"),
  listAuditLogs: () => request<AuditLogItem[]>("/audit-logs"),

  listIngestionJobs: () => request<IngestionJobsResponse>("/ingestion/jobs"),
  enqueueIngestionJob: (params: { hs_code: string; origin: string; destination?: string; force_refresh?: boolean }) => {
    const qs = new URLSearchParams({
      hs_code: params.hs_code,
      origin: params.origin,
      force_refresh: String(Boolean(params.force_refresh)),
    });
    if (params.destination) qs.set("destination", params.destination);
    return request<{
      job_id: string;
      hs_code: string;
      origin_iso2: string;
      destination_iso2: string;
      status: string;
      dispatch_mode: string;
      started_at: string;
    }>(`/ingestion/jobs?${qs.toString()}`, { method: "POST" });
  },

  listDocuments: (params?: { resource_type?: string; resource_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.resource_type) qs.set("resource_type", params.resource_type);
    if (params?.resource_id) qs.set("resource_id", params.resource_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<DocumentVaultItem[]>(`/documents${suffix}`);
  },
  getRouteOptions: (origin: string, destination: string) =>
    request<RouteOptions>(`/routes/options?origin=${encodeURIComponent(origin)}&destination=${encodeURIComponent(destination)}`),
  documentLink: (id: string) => request<{ signed_download_path: string }>(`/documents/${encodeURIComponent(id)}/signed-url`, { method: "POST" }),
  cancelOrder: (id: string, reason: string) =>
    request<{ id: string; status: string }>(`/orders/${encodeURIComponent(id)}/cancel`, { method: "POST", body: JSON.stringify({ reason }) }),
  disputeOrder: (id: string, reason: string) =>
    request<{ id: string; status: string }>(`/orders/${encodeURIComponent(id)}/dispute`, { method: "POST", body: JSON.stringify({ reason }) }),
  listNotifications: () =>
    request<{ unread: number; items: { id: string; kind: string; title: string; body: string; link: string; created_at: string; read: boolean }[] }>("/notifications"),
  markNotificationsRead: () => request<{ marked: number }>("/notifications/read-all", { method: "POST" }),
  declarePayment: (id: string, amount_usd: number, reference: string) =>
    request<{ id: string; payment_status: string }>(`/orders/${encodeURIComponent(id)}/payment/declare`, { method: "POST", body: JSON.stringify({ amount_usd, reference }) }),
  confirmPayment: (id: string, received_usd: number) =>
    request<{ id: string; payment_status: string }>(`/orders/${encodeURIComponent(id)}/payment/confirm`, { method: "POST", body: JSON.stringify({ received_usd }) }),
  getKyb: (companyId: string) => request<KybSnapshot>(`/companies/${encodeURIComponent(companyId)}/kyb`),
  submitKyb: (companyId: string) => request<KybSnapshot>(`/companies/${encodeURIComponent(companyId)}/kyb/submit`, { method: "POST" }),
  kybQueue: () => request<KybSnapshot[]>("/admin/kyb/queue"),
  decideKyb: (companyId: string, approve: boolean, note: string) =>
    request<KybSnapshot>(`/admin/kyb/${encodeURIComponent(companyId)}/decision`, { method: "POST", body: JSON.stringify({ approve, note }) }),
  uploadDocument: (formData: FormData) =>
    request<DocumentVaultItem>("/documents/upload", {
      method: "POST",
      body: formData,
    }),
};
