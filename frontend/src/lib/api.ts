import type {
  AdvisorQueryResponse,
  CompanyProfile,
  CountrySummary,
  FinancialPerspective,
  HSCodeSummary,
  IncotermType,
  LandedCostResponse,
  MatchCandidate,
  NegotiationAnalysisResponse,
  OpportunitySearchResponse,
  RFQItem,
  TariffComparisonItem,
  TradeAgreementItem,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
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
  getRfqs: (hsCode?: string) =>
    request<RFQItem[]>(hsCode ? `/rfqs?hs_code=${encodeURIComponent(hsCode)}` : "/rfqs"),
  getRfqMatches: (rfqId: string) => request<MatchCandidate[]>(`/rfqs/${rfqId}/matches`),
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
