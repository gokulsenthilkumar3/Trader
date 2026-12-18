"use client";

import { useEffect, useState } from "react";
import { AdvisorTab } from "@/components/AdvisorTab";
import { FtaMatrixTab } from "@/components/FtaMatrixTab";
import { LandedCostTab } from "@/components/LandedCostTab";
import { MarketplaceTab } from "@/components/MarketplaceTab";
import { OpportunityTab } from "@/components/OpportunityTab";
import { api, setActorContext } from "@/lib/api";
import type {
  CountrySummary,
  FinancialPerspective,
  HSCodeSummary,
  MarketOpportunityResult,
  OpportunitySearchResponse,
  ProductIntelligenceResponse,
  TariffComparisonItem,
  TradeAgreementItem,
} from "@/lib/types";
import {
  Bot,
  Calculator,
  FileCheck2,
  Globe,
  Handshake,
  Search,
  TrendingUp,
} from "lucide-react";

type ActiveTab = "opportunities" | "landed-cost" | "fta" | "marketplace" | "advisor";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("opportunities");
  const [originCountry, setOriginCountry] = useState("IN");
  const [hsCode, setHsCode] = useState("850152");
  const [perspective, setPerspective] = useState<FinancialPerspective>("exporter");
  const [actorOrg, setActorOrg] = useState("comp_in_kovai_motors|exporter");

  const [countries, setCountries] = useState<CountrySummary[]>([]);
  const [hsCatalog, setHsCatalog] = useState<HSCodeSummary[]>([]);
  const [oppsData, setOppsData] = useState<OpportunitySearchResponse | null>(null);
  const [productIntel, setProductIntel] = useState<ProductIntelligenceResponse | null>(null);
  const [tariffs, setTariffs] = useState<TariffComparisonItem[]>([]);
  const [agreements, setAgreements] = useState<TradeAgreementItem[]>([]);
  const [selectedCompare, setSelectedCompare] = useState<string[]>(["GB", "DE", "AE"]);
  const [landedDest, setLandedDest] = useState("GB");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getCountries(), api.searchHsCodes(), api.getAgreements()])
      .then(([cList, hList, aList]) => {
        setCountries(cList);
        setHsCatalog(hList);
        setAgreements(aList);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to connect to TradeBridge API");
      });
  }, []);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      api.searchOpportunities({
        origin_country: originCountry,
        hs_code: hsCode,
        quantity: 1000,
        perspective,
      }),
      api.getProductIntelligence(hsCode),
      api.compareTariffs(hsCode, originCountry, true),
    ])
      .then(([oppRes, prodRes, tariffRes]) => {
        setOppsData(oppRes);
        setProductIntel(prodRes);
        setTariffs(tariffRes);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load market intelligence");
      })
      .finally(() => setLoading(false));
  }, [originCountry, hsCode, perspective]);

  const currentHs = hsCatalog.find((h) => h.code === hsCode);

  const toggleCompare = (iso2: string) => {
    setSelectedCompare((prev) =>
      prev.includes(iso2) ? prev.filter((c) => c !== iso2) : [...prev.slice(-2), iso2]
    );
  };

  const handleSimulateLandedCost = (market: MarketOpportunityResult) => {
    setLandedDest(market.country_iso2);
    setActiveTab("landed-cost");
  };

  const handleActorChange = (val: string) => {
    setActorOrg(val);
    const [orgId, role] = val.split("|");
    setActorContext(orgId, role);
  };

  const navItems: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    { id: "opportunities", label: "Opportunity & Product Explorer", icon: <TrendingUp className="h-4 w-4" /> },
    { id: "landed-cost", label: "Landed Cost", icon: <Calculator className="h-4 w-4" /> },
    { id: "fta", label: "2026 FTA & CBAM", icon: <FileCheck2 className="h-4 w-4" /> },
    { id: "marketplace", label: "Buyers & Trade Match", icon: <Handshake className="h-4 w-4" /> },
    { id: "advisor", label: "AI Advisor & Execution", icon: <Bot className="h-4 w-4" /> },
  ];

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#070b14]/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Globe className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-bold tracking-tight text-white">TradeBridge</span>
                <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-sky-300">
                  v0.2 · Next 16 + PG18 Ready
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Global Trade Intelligence · Landed Cost · 2026 FTA/CBAM · Buyer–Seller Match
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5">
              <Search className="h-3.5 w-3.5 text-slate-400" />
              <select
                value={hsCode}
                onChange={(e) => setHsCode(e.target.value)}
                aria-label="Select HS Code"
                className="bg-transparent text-slate-100 focus:outline-none"
              >
                {hsCatalog.map((h) => (
                  <option key={h.code} value={h.code} className="bg-slate-900">
                    HS {h.code} — {h.sector}
                  </option>
                ))}
              </select>
            </div>

            <select
              value={originCountry}
              onChange={(e) => setOriginCountry(e.target.value)}
              aria-label="Origin Country"
              className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            >
              {countries.map((c) => (
                <option key={c.iso2} value={c.iso2}>
                  Origin: {c.name} ({c.iso2})
                </option>
              ))}
            </select>

            <select
              value={perspective}
              onChange={(e) => setPerspective(e.target.value as FinancialPerspective)}
              aria-label="User Persona"
              className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 capitalize text-slate-100"
            >
              <option value="exporter">View: Exporter</option>
              <option value="manufacturer">View: Manufacturer</option>
              <option value="freight_forwarder">View: Freight Forwarder</option>
              <option value="importer">View: Importer</option>
              <option value="distributor">View: Distributor</option>
              <option value="retailer">View: Retailer</option>
              <option value="end_customer">View: End Customer</option>
            </select>

            <select
              value={actorOrg}
              onChange={(e) => handleActorChange(e.target.value)}
              aria-label="Active Organization Tenant"
              className="rounded-lg border border-amber-500/40 bg-slate-900 px-2.5 py-1.5 text-amber-200"
            >
              <option value="comp_in_kovai_motors|exporter">Org: Kovai Drives (Exporter)</option>
              <option value="comp_gb_midlands_eng|importer">Org: Midlands Motion (GB Buyer)</option>
              <option value="comp_de_rhein_ind|importer">Org: RheinWerk (DE Buyer)</option>
              <option value="platform_admin|admin">Org: Platform Admin</option>
            </select>
          </div>
        </div>

        <div className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-5">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-medium whitespace-nowrap transition ${
                  active
                    ? "border-sky-400 text-sky-300"
                    : "border-transparent text-slate-400 hover:text-slate-200"
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-5 py-6">
        {error && (
          <div className="mb-5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
            <strong>API Connection Notice:</strong> {error}. Make sure the FastAPI backend is
            running on <code className="font-mono">http://127.0.0.1:8000</code>.
          </div>
        )}

        {activeTab === "opportunities" && (
          <OpportunityTab
            data={oppsData}
            productIntel={productIntel}
            loading={loading}
            selectedCompare={selectedCompare}
            onToggleCompare={toggleCompare}
            onSimulateLandedCost={handleSimulateLandedCost}
          />
        )}

        {activeTab === "landed-cost" && (
          <LandedCostTab
            originCountry={originCountry}
            hsCode={hsCode}
            countries={countries}
            hsMeta={currentHs}
            initialDest={landedDest}
          />
        )}

        {activeTab === "fta" && (
          <FtaMatrixTab hsCode={hsCode} tariffs={tariffs} agreements={agreements} />
        )}

        {activeTab === "marketplace" && <MarketplaceTab hsCode={hsCode} />}

        {activeTab === "advisor" && (
          <AdvisorTab originCountry={originCountry} hsCode={hsCode} />
        )}
      </main>
    </div>
  );
}
