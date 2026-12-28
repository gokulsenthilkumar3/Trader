"use client";

import React, { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AdvisorTab } from "@/components/AdvisorTab";
import { AppShell } from "@/components/AppShell";
import { FtaMatrixTab } from "@/components/FtaMatrixTab";
import { LandedCostTab } from "@/components/LandedCostTab";
import { MarketplaceTab } from "@/components/MarketplaceTab";
import { OpportunityTab } from "@/components/OpportunityTab";
import { OrdersTab } from "@/components/OrdersTab";
import { useWorkspace } from "@/components/Providers";
import { SkeletonRows } from "@/components/ui";

type TabId = "opportunities" | "landed-cost" | "fta" | "marketplace" | "orders" | "advisor";

const VALID_TABS: ReadonlySet<string> = new Set([
  "opportunities",
  "landed-cost",
  "fta",
  "marketplace",
  "orders",
  "advisor",
]);

function WorkspaceContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setDestCountry } = useWorkspace();
  const urlTab = searchParams.get("tab") ?? "opportunities";
  const activeTab: TabId = VALID_TABS.has(urlTab) ? (urlTab as TabId) : "opportunities";
  const [simDestination, setSimDestination] = useState<string>(searchParams.get("dest") || "GB");

  const handleSelectSection = (sec: string) => {
    if (!VALID_TABS.has(sec)) return;
    const nextTab = sec as TabId;
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", nextTab);
    router.replace(`/?${params.toString()}`, { scroll: false });
  };

  const handleSimulateCountry = (iso2: string) => {
    setSimDestination(iso2);
    setDestCountry(iso2);
    const params = new URLSearchParams(searchParams.toString());
    params.set("dest", iso2);
    params.set("tab", "landed-cost");
    router.replace(`/?${params.toString()}`, { scroll: false });
  };

  const headerMeta: Record<TabId, { title: string; subtitle: string }> = {
    opportunities: {
      title: "Market opportunities",
      subtitle: "Compare live UN Comtrade demand, tariffs, CBAM exposure, and net export margins.",
    },
    "landed-cost": {
      title: "Landed cost calculator",
      subtitle: "Model Incoterms, freight, insurance, preferential duties, VAT, and net margin waterfall.",
    },
    fta: {
      title: "FTA & tariff matrix",
      subtitle: "Inspect bilateral MFN vs preferential rates, rules of origin, and active trade corridors.",
    },
    marketplace: {
      title: "Global trade marketplace",
      subtitle: "Browse physical goods, digital exports & services alongside verified RFQs and KYB profiles.",
    },
    orders: {
      title: "Orders & risk execution",
      subtitle: "Track purchase orders, shipping documentation timelines, freight rates, and payment risk.",
    },
    advisor: {
      title: "Trade research advisor",
      subtitle: "Query database-grounded trade intelligence, agreements, and tariff differentials.",
    },
  };

  const meta = headerMeta[activeTab];

  return (
    <AppShell
      title={meta.title}
      subtitle={meta.subtitle}
      activeSection={activeTab}
      onSelectSection={handleSelectSection}
    >
      <div key={activeTab} className="page-enter">
        {activeTab === "opportunities" && (
          <OpportunityTab onSimulateCountry={handleSimulateCountry} />
        )}
        {activeTab === "landed-cost" && (
          <LandedCostTab initialDestination={simDestination} />
        )}
        {activeTab === "fta" && <FtaMatrixTab />}
        {activeTab === "marketplace" && <MarketplaceTab />}
        {activeTab === "orders" && <OrdersTab />}
        {activeTab === "advisor" && <AdvisorTab />}
      </div>
    </AppShell>
  );
}

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl p-8">
          <SkeletonRows rows={6} />
        </div>
      }
    >
      <WorkspaceContent />
    </Suspense>
  );
}
