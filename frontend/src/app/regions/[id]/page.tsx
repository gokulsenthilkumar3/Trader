"use client";

import React, { use, useMemo } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import { Badge, Button, DataColumn, DataTable, EmptyState, Panel, SkeletonRows } from "@/components/ui";
import { api } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { ArrowLeft } from "lucide-react";

type RegionCountryRow = {
  iso2: string;
  name: string;
  flag_emoji: string;
  currency: string;
  applied_tariff_mean_pct: number;
  ease_of_entry_score: number;
};

export default function RegionProfilePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { currency, openCountryDrawer } = useWorkspace();

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const regionsQuery = useQuery({ queryKey: ["regions"], queryFn: api.getRegions });
  const profileQuery = useQuery({
    queryKey: ["region-profile", id],
    queryFn: () => api.getRegionProfile(id),
  });

  const fxRates = fxQuery.data?.rates ?? { USD: 1 };
  const fxMult = currency === "USD" ? 1 : fxRates[currency] ?? 1;
  const prof = profileQuery.data;

  const productsChartOption = useMemo(() => {
    const items = [...(prof?.top_products ?? [])].reverse();
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 165, right: 24, top: 16, bottom: 28 },
      xAxis: {
        type: "value",
        axisLabel: { color: "#64748B", formatter: (v: number) => `${(v / 1e6).toFixed(0)}M` },
      },
      yAxis: {
        type: "category",
        data: items.map((p) => `${p.hs_code} · ${p.title.slice(0, 22)}`),
        axisLabel: { fontSize: 11 },
      },
      series: [
        {
          name: `Imports (${currency})`,
          type: "bar",
          barWidth: 16,
          itemStyle: { color: "#0F766E", borderRadius: [0, 6, 6, 0] },
          data: items.map((p) => Math.round(p.trade_value_usd * fxMult)),
        },
      ],
    };
  }, [prof?.top_products, currency, fxMult]);

  const memberColumns: DataColumn<RegionCountryRow>[] = [
    {
      key: "name",
      header: "Country",
      render: (c) => (
        <button
          type="button"
          onClick={() => openCountryDrawer(c.iso2)}
          className="flex items-center gap-2 font-semibold text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
        >
          <span>{c.flag_emoji}</span>
          <span>{c.name}</span>
          <span className="text-[11.5px] text-[var(--muted)]">({c.iso2})</span>
        </button>
      ),
      exportValue: (c) => `${c.name} (${c.iso2})`,
    },
    {
      key: "currency",
      header: "Currency",
      render: (c) => <span className="num text-[var(--muted)]">{c.currency}</span>,
      exportValue: (c) => c.currency,
    },
    {
      key: "tariff",
      header: "Mean tariff",
      align: "right",
      render: (c) => <span className="num text-[var(--ink)]">{c.applied_tariff_mean_pct}%</span>,
      exportValue: (c) => c.applied_tariff_mean_pct,
    },
    {
      key: "ease",
      header: "Ease of entry",
      align: "right",
      render: (c) => <span className="num font-semibold text-[var(--brand)]">{c.ease_of_entry_score}</span>,
      exportValue: (c) => c.ease_of_entry_score,
    },
    {
      key: "profile",
      header: "Profile",
      align: "right",
      hideable: false,
      render: (c) => (
        <Link
          href={`/countries/${c.iso2}`}
          className="rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[11.5px] font-medium text-[var(--brand)] hover:border-[var(--brand)]"
        >
          Open page
        </Link>
      ),
    },
  ];

  return (
    <AppShell
      title={prof ? `Region: ${prof.name}` : `Region ${id}`}
      subtitle="Regional tariff corridor, ISO member markets, and top HS import demand"
      activeSection="countries"
    >
      <div className="space-y-6 page-enter">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[12.5px] text-[var(--ink)] hover:border-[var(--brand)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Workspace
          </Link>

          <div className="flex flex-wrap gap-1.5">
            {(regionsQuery.data ?? []).map((reg) => (
              <Link
                key={reg.id}
                href={`/regions/${encodeURIComponent(reg.id)}`}
                className={`rounded-full border px-3 py-1 text-[11.5px] font-medium transition ${
                  reg.id === prof?.region_id || reg.id === id
                    ? "border-[var(--brand)] bg-[var(--brand)] text-white"
                    : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)] hover:text-[var(--ink)]"
                }`}
              >
                {reg.name} ({reg.country_count})
              </Link>
            ))}
          </div>
        </div>

        {profileQuery.isError && (
          <div className="flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
            <span>{(profileQuery.error as Error).message}</span>
            <Button size="sm" onClick={() => void profileQuery.refetch()}>
              Retry
            </Button>
          </div>
        )}

        {profileQuery.isLoading ? (
          <SkeletonRows rows={6} />
        ) : prof ? (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Countries covered</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--ink)]">
                  {prof.country_count}
                </div>
              </div>
              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Regional tracked imports</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--brand)]">
                  {formatMoney(prof.total_imports_usd, currency, fxRates, true)}
                </div>
              </div>
              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Latest Comtrade period</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--ink)]">
                  {prof.period ?? "—"}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              {prof.top_products.length > 0 ? (
                <EChartBox
                  title={`Top imports across ${prof.name}`}
                  subtitle={`Total regional demand in ${currency}`}
                  option={productsChartOption}
                  height={300}
                  csvRows={prof.top_products}
                  fileBaseName={`region-${prof.region_id}-products`}
                />
              ) : (
                <Panel title="Top imported HS products">
                  <EmptyState
                    title="No product observations ingested"
                    description={`No Comtrade imports yet for ${prof.name}.`}
                  />
                </Panel>
              )}

              <Panel title="Regional FTAs & corridors">
                {prof.agreements.length === 0 ? (
                  <EmptyState
                    title="No preferential corridor mapped"
                    description={`No bilateral agreements mapped to ${prof.name}.`}
                  />
                ) : (
                  <div className="space-y-3">
                    {prof.agreements.map((ag) => (
                      <div key={ag.id} className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--ink)]">{ag.name}</span>
                          <Badge tone={ag.status === "in_force" ? "positive" : "warning"}>
                            {ag.status}
                          </Badge>
                        </div>
                        <p className="mt-1 text-[12px] text-[var(--muted)]">{ag.summary}</p>
                      </div>
                    ))}
                  </div>
                )}
              </Panel>
            </div>

            <Panel title={`Member economies in ${prof.name}`} subtitle="Click any country to inspect verdict drawer">
              <DataTable
                data={prof.countries}
                columns={memberColumns}
                rowKey={(c) => c.iso2}
                exportTitle={`Region Economies ${prof.name}`}
              />
            </Panel>
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
