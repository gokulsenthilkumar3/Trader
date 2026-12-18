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
  Building2,
  Calculator,
  ClipboardList,
  Compass,
  FileSpreadsheet,
  Handshake,
  MapPin,
  Menu,
  Package,
  TrendingUp,
  UserCheck,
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
        <div className="flex items-center gap-3 px-3 pb-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0F766E] text-white shadow-sm">
            <Compass className="h-5 w-5" />
          </div>
          <div>
            <div className="font-serif text-[16px] font-semibold tracking-tight text-[#1F2933]">
              TradeBridge
            </div>
            <div className="text-[11px] text-[#6B7280]">Calm trading desk</div>
          </div>
        </div>

        <div className="px-2 pb-2 text-[11px] font-medium text-[#6B7280]">Workspace</div>
        <nav className="space-y-1">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                aria-current={active ? "page" : undefined}
                onClick={() => {
                  setActiveTab(item.id);
                  setMobileNavOpen(false);
                }}
                className="nav-item w-full text-left text-[13.5px]"
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="rounded-xl border border-[#E8E1D6] bg-white/75 p-3 text-[12px] text-[#6B7280]">
        <div className="font-medium text-[#1F2933]">Data baseline</div>
        <div className="mt-1.5 flex items-center justify-between">
          <span>API v0.2</span>
          <StatusBadge tone="warning">Illustrative MVP</StatusBadge>
        </div>
      </div>
    </div>
  );

  const chipClass =
    "inline-flex items-center gap-1.5 rounded-full border border-[#E8E1D6] bg-white px-3 py-1.5 text-[12.5px] font-medium text-[#1F2933] shadow-[0_1px_2px_rgba(31,41,51,0.03)] transition duration-150 hover:border-[#0F766E]/40 focus-within:border-[#0F766E] focus-within:ring-2 focus-within:ring-[#D9F0EC]";

  return (
    <div className="flex min-h-screen bg-[#FAF7F2] text-[#1F2933]">
      {/* Fixed Left Sidebar (Desktop) */}
      <aside className="sidebar fixed inset-y-0 left-0 z-30 hidden w-60 lg:block">
        <SidebarNav />
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#1F2933]/25 backdrop-blur-[2px]"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="sidebar relative z-50 w-60">
            <button
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation"
              className="absolute right-3 top-4 rounded-full p-1 text-[#6B7280] hover:bg-white"
            >
              <X className="h-4 w-4" />
            </button>
            <SidebarNav />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col lg:pl-60">
        {/* Glassy Warm Paper Navbar with Soft Pill Chips */}
        <header className="navbar flex flex-wrap items-center justify-between gap-2.5 px-4 py-3 lg:px-7">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="rounded-full border border-[#E8E1D6] bg-white p-2 text-[#1F2933] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className={chipClass}>
              <Package className="h-3.5 w-3.5 text-[#0F766E]" />
              <select
                value={hsCode}
                onChange={(e) => setHsCode(e.target.value)}
                aria-label="Select HS Code"
                className="cursor-pointer bg-transparent pr-1 text-[12.5px] font-medium text-[#1F2933] focus:outline-none"
              >
                {hsCatalog.map((h) => (
                  <option key={h.code} value={h.code}>
                    HS {h.code} · {h.sector}
                  </option>
                ))}
              </select>
            </div>

            <div className={chipClass}>
              <MapPin className="h-3.5 w-3.5 text-[#0F766E]" />
              <select
                value={originCountry}
                onChange={(e) => setOriginCountry(e.target.value)}
                aria-label="Origin Country"
                className="cursor-pointer bg-transparent pr-1 text-[12.5px] font-medium text-[#1F2933] focus:outline-none"
              >
                {countries.map((c) => (
                  <option key={c.iso2} value={c.iso2}>
                    From {c.name} ({c.iso2})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className={`${chipClass} hidden sm:inline-flex`}>
              <UserCheck className="h-3.5 w-3.5 text-[#0F766E]" />
              <select
                value={perspective}
                onChange={(e) => setPerspective(e.target.value as FinancialPerspective)}
                aria-label="User Perspective"
                className="cursor-pointer bg-transparent pr-1 text-[12.5px] font-medium text-[#1F2933] focus:outline-none"
              >
                <option value="exporter">Exporter view</option>
                <option value="manufacturer">Manufacturer view</option>
                <option value="freight_forwarder">Forwarder view</option>
                <option value="importer">Importer view</option>
                <option value="distributor">Distributor view</option>
                <option value="retailer">Retailer view</option>
                <option value="end_customer">End customer view</option>
              </select>
            </div>

            <div className={`${chipClass} !border-[#0F766E]/25 !bg-[#D9F0EC]/45`}>
              <Building2 className="h-3.5 w-3.5 text-[#0F766E]" />
              <select
                value={actorOrg}
                onChange={(e) => handleActorChange(e.target.value)}
                aria-label="Active Organization Tenant"
                className="cursor-pointer bg-transparent pr-1 text-[12.5px] font-semibold text-[#0F766E] focus:outline-none"
              >
                <option value="comp_in_kovai_motors|exporter">Kovai Drives (Exporter)</option>
                <option value="comp_gb_midlands_eng|importer">Midlands Motion (GB Buyer)</option>
                <option value="comp_de_rhein_ind|importer">RheinWerk (DE Buyer)</option>
                <option value="platform_admin|admin">Platform Admin</option>
              </select>
            </div>
          </div>
        </header>

        {/* Page Title & Full-Width Workspace */}
        <main className="flex-1 px-4 py-6 lg:px-7">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h1 className="text-[26px] font-semibold leading-8 text-[#1F2933]">{meta.title}</h1>
              <p className="mt-1 text-[13.5px] text-[#6B7280]">{meta.subtitle}</p>
            </div>
            <div className="text-[12.5px] text-[#6B7280]">
              Active product: <span className="num font-semibold text-[#1F2933]">HS {hsCode}</span>
            </div>
          </div>

          {error && (
            <div className="mb-5 rounded-[14px] border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#A8382E]">
              <strong>API connection error:</strong> {error}. Confirm FastAPI is running on{" "}
              <code className="font-mono">http://127.0.0.1:8000</code>.
            </div>
          )}

          <div key={activeTab} className="page-enter">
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
          </div>
        </main>
      </div>
    </div>
  );
}
