"use client";

import { useEffect, useState } from "react";
import { AdvisorTab } from "@/components/AdvisorTab";
import { FtaMatrixTab } from "@/components/FtaMatrixTab";
import { LandedCostTab } from "@/components/LandedCostTab";
import { MarketplaceTab } from "@/components/MarketplaceTab";
import { OpportunityTab } from "@/components/OpportunityTab";
import { OrdersTab } from "@/components/OrdersTab";
import { StatusBadge } from "@/components/ui";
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
  BookOpen,
  Calculator,
  ClipboardList,
  FileSpreadsheet,
  Globe,
  Handshake,
  Menu,
  Search,
  TrendingUp,
  X,
} from "lucide-react";

type ActiveTab = "opportunities" | "landed-cost" | "fta" | "marketplace" | "orders" | "advisor";

const TAB_META: Record<ActiveTab, { title: string; subtitle: string }> = {
  opportunities: {
    title: "Market opportunities",
    subtitle: "Discover export markets, unit-value spreads, and competitor benchmarks",
  },
  "landed-cost": {
    title: "Landed cost calculator",
    subtitle: "Incoterms 2020 cost waterfall, recoverable VAT, and EU CBAM carbon impact",
  },
  fta: {
    title: "FTA & tariff matrix",
    subtitle: "2025–2026 India agreements, preferential duties, rules of origin, and NTMs",
  },
  marketplace: {
    title: "Buyer & supplier marketplace",
    subtitle: "Opt-in KYB directory, RFQs, weighted matching, and neutral negotiation",
  },
  orders: {
    title: "Orders & execution",
    subtitle: "Purchase order tracking, shipping documentation, freight, and risk screening",
  },
  advisor: {
    title: "Trade advisor",
    subtitle: "Structured research queries backed by verified database tables",
  },
};

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("opportunities");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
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
    { id: "opportunities", label: "Opportunities", icon: <TrendingUp className="h-4 w-4" /> },
    { id: "landed-cost", label: "Landed cost", icon: <Calculator className="h-4 w-4" /> },
    { id: "fta", label: "FTA matrix", icon: <FileSpreadsheet className="h-4 w-4" /> },
    { id: "marketplace", label: "Marketplace", icon: <Handshake className="h-4 w-4" /> },
    { id: "orders", label: "Orders", icon: <ClipboardList className="h-4 w-4" /> },
    { id: "advisor", label: "Trade advisor", icon: <BookOpen className="h-4 w-4" /> },
  ];

  const meta = TAB_META[activeTab];

  const SidebarNav = () => (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex h-14 items-center gap-2.5 border-b border-[#E1E6E8] px-4">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#37688A] text-white">
            <Globe className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[13px] font-bold tracking-tight text-[#263746]">TRADEBRIDGE</div>
            <div className="text-[10px] font-medium text-[#687887]">Global Trade Intel</div>
          </div>
        </div>

        <div className="px-3 pt-4">
          <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#687887]">
            Workspace
          </div>
          <nav className="space-y-0.5">
            {navItems.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setActiveTab(item.id);
                    setMobileNavOpen(false);
                  }}
                  className={`flex h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium transition duration-150 ${
                    active
                      ? "bg-[#37688A]/10 text-[#37688A]"
                      : "text-[#687887] hover:bg-[#F4F5F3] hover:text-[#263746]"
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </div>

      <div className="border-t border-[#E1E6E8] p-3 text-[11px] text-[#687887]">
        <div className="font-medium text-[#263746]">Environment</div>
        <div className="mt-1 flex items-center justify-between">
          <span>API v0.2</span>
          <StatusBadge tone="warning">Seeded MVP</StatusBadge>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F4F5F3] text-[#263746]">
      {/* Fixed Left Sidebar (Desktop) */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-56 border-r border-[#E1E6E8] bg-white lg:block">
        <SidebarNav />
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#263746]/30"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-50 w-56 border-r border-[#E1E6E8] bg-white">
            <button
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation"
              className="absolute right-2 top-3 rounded p-1 text-[#687887] hover:bg-[#F4F5F3]"
            >
              <X className="h-4 w-4" />
            </button>
            <SidebarNav />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col lg:pl-56">
        {/* Compact Enterprise Top Bar */}
        <header className="sticky top-0 z-20 flex h-14 flex-wrap items-center justify-between gap-3 border-b border-[#E1E6E8] bg-white px-4 lg:px-6">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg border border-[#E1E6E8] p-1.5 text-[#263746] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="flex items-center gap-1.5 rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] px-2.5">
              <Search className="h-3.5 w-3.5 text-[#687887]" />
              <select
                value={hsCode}
                onChange={(e) => setHsCode(e.target.value)}
                aria-label="Select HS Code"
                className="h-8 bg-transparent text-[13px] font-medium text-[#263746] focus:outline-none"
              >
                {hsCatalog.map((h) => (
                  <option key={h.code} value={h.code}>
                    HS {h.code} — {h.sector}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[12px]">
            <select
              value={originCountry}
              onChange={(e) => setOriginCountry(e.target.value)}
              aria-label="Origin Country"
              className="h-8 rounded-lg border border-[#E1E6E8] bg-white px-2.5 text-[#263746]"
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
              aria-label="User Perspective"
              className="hidden h-8 rounded-lg border border-[#E1E6E8] bg-white px-2.5 capitalize text-[#263746] sm:block"
            >
              <option value="exporter">Role: Exporter</option>
              <option value="manufacturer">Role: Manufacturer</option>
              <option value="freight_forwarder">Role: Freight forwarder</option>
              <option value="importer">Role: Importer</option>
              <option value="distributor">Role: Distributor</option>
              <option value="retailer">Role: Retailer</option>
              <option value="end_customer">Role: End customer</option>
            </select>

            <select
              value={actorOrg}
              onChange={(e) => handleActorChange(e.target.value)}
              aria-label="Active Organization Tenant"
              className="h-8 rounded-lg border border-[#37688A]/30 bg-[#37688A]/5 px-2.5 font-medium text-[#37688A]"
            >
              <option value="comp_in_kovai_motors|exporter">Org: Kovai Drives (Exporter)</option>
              <option value="comp_gb_midlands_eng|importer">Org: Midlands Motion (GB Buyer)</option>
              <option value="comp_de_rhein_ind|importer">Org: RheinWerk (DE Buyer)</option>
              <option value="platform_admin|admin">Org: Platform Admin</option>
            </select>
          </div>
        </header>

        {/* Page Title & Full-Width Workspace */}
        <main className="flex-1 px-4 py-5 lg:px-6">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h1 className="text-[20px] font-semibold leading-7 text-[#263746]">{meta.title}</h1>
              <p className="text-[13px] text-[#687887]">{meta.subtitle}</p>
            </div>
            <div className="text-[12px] text-[#687887]">
              Active product: <span className="font-medium text-[#263746]">HS {hsCode}</span>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-[#B75F5B]/40 bg-[#B75F5B]/10 px-4 py-3 text-[13px] text-[#964643]">
              <strong>API connection error:</strong> {error}. Confirm FastAPI is running on{" "}
              <code className="font-mono">http://127.0.0.1:8000</code>.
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

          {activeTab === "orders" && <OrdersTab originCountry={originCountry} />}

          {activeTab === "advisor" && (
            <AdvisorTab originCountry={originCountry} hsCode={hsCode} />
          )}
        </main>
      </div>
    </div>
  );
}
