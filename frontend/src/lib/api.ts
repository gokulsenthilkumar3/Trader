import type {
  AdvisorQueryResponse,
  CompanyProfile,
  CountrySummary,
  DisplayCurrency,
  FinancialPerspective,
  FreightQuoteResponse,
  HSCodeSummary,
  IncotermType,
  LandedCostResponse,
  MatchCandidate,
  NegotiationAnalysisResponse,
  OpportunitySearchResponse,
  ProductIntelligenceResponse,
  QuotationItem,
  RFQItem,
  RiskAssessResponse,
  TariffComparisonItem,
  TradeAgreementItem,
  TradeOrderItem,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

let activeActorHeaders: Record<string, string> = {
  "X-User-Id": "demo_user",
  "X-Org-Id": "comp_in_kovai_motors",
  "X-Role": "exporter",
};

export function setActorContext(orgId: string, role: string, userId = "demo_user") {
  activeActorHeaders = {
    "X-User-Id": userId,
    "X-Org-Id": orgId,
    "X-Role": role,
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...activeActorHeaders,
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getCountries: () => request<CountrySummary[]>("/countries"),
  searchHsCodes: (q = "") => request<HSCodeSummary[]>(`/products/search?q=${encodeURIComponent(q)}`),
  getProductIntelligence: (hsCode: string) =>
    request<ProductIntelligenceResponse>(`/products/${encodeURIComponent(hsCode)}/intelligence`),
  searchOpportunities: (payload: {
    origin_country: string;
    hs_code: string;
    quantity: number;
    exporter_unit_price_usd?: number;
    apply_preferential_fta?: boolean;
    verified_cbam_intensity_tco2_per_ton?: number | null;
    perspective?: FinancialPerspective;
  }) =>
    request<OpportunitySearchResponse>("/opportunities/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  calculateLandedCost: (payload: {
    origin_country: string;
    destination_country: string;
    hs_code: string;
    quantity: number;
    unit_factory_cost_usd: number;
    unit_weight_kg: number;
    incoterm: IncotermType;
    apply_preferential_fta: boolean;
    include_recoverable_vat: boolean;
    display_currency: DisplayCurrency;
    target_buyer_selling_price_usd?: number;
    verified_emissions_tco2_per_ton?: number | null;
    perspective: FinancialPerspective;
  }) =>
    request<LandedCostResponse>("/landed-cost/calculate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compareTariffs: (hsCode: string, origin = "IN", applyFta = true) =>
    request<TariffComparisonItem[]>(
      `/tariffs/compare?hs_code=${encodeURIComponent(hsCode)}&origin=${encodeURIComponent(origin)}&apply_preferential_fta=${applyFta}`
    ),
  getAgreements: () => request<TradeAgreementItem[]>("/agreements"),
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
  listOrders: () => request<TradeOrderItem[]>("/orders"),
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
  askAdvisor: (payload: { question: string; origin_country: string; hs_code?: string }) =>
    request<AdvisorQueryResponse>("/advisor/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
