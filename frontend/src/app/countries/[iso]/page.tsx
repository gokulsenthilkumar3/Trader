"use client";

import React, { use, useMemo } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  DataColumn,
  DataTable,
  EmptyState,
  Panel,
  SkeletonRows,
  useToast,
} from "@/components/ui";
import { api } from "@/lib/api";
import { fieldSourceLabel, formatMoney, formatPct } from "@/lib/format";
import { ArrowLeft, Globe2, RefreshCw, ShieldAlert } from "lucide-react";

type CountryProdRow = {
  hs_code: string;
  title: string;
  sector: string;
  trade_value_usd: number;
  yoy_growth_pct: number;
  unit_value_usd: number | null;
  period: string;
};

export default function CountryProfilePage({
  params,
}: {
  params: Promise<{ iso: string }>;
}) {
  const { iso } = use(params);
  const isoUpper = iso.toUpperCase();
  const { currency, hsCode, originCountry, openCountryDrawer } = useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const profileQuery = useQuery({
    queryKey: ["country-profile", isoUpper],
    queryFn: () => api.getCountryProfile(isoUpper),
  });

  const refreshMutation = useMutation({
    mutationFn: () =>
      api.triggerOnDemandIngestion({
        hs_code: hsCode,
        origin: originCountry,
        destination: isoUpper,
        force_refresh: true,
      }),
    onSuccess: (res) => {
      toast({
        title: `Refreshed ${isoUpper} trade data`,
        description: `${res.records_ingested} flows, ${res.tariffs_refreshed} tariff updates.`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["country-profile", isoUpper] });
    },
    onError: (e: Error) => toast({ title: "Refresh failed", description: e.message, tone: "error" }),
  });

  const fxRates = fxQuery.data?.rates ?? { USD: 1 };
  const fxMult = currency === "USD" ? 1 : fxRates[currency] ?? 1;
  const prof = profileQuery.data;

  const productsChartOption = useMemo(() => {
    const items = [...(prof?.top_products ?? [])].reverse();
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 170, right: 24, top: 16, bottom: 28 },
      xAxis: {
        type: "value",
        axisLabel: { color: "#64748B", formatter: (v: number) => `${(v / 1e6).toFixed(0)}M` },
      },
      yAxis: {
        type: "category",
        data: items.map((p) => `${p.hs_code} · ${p.title.slice(0, 24)}`),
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

  const productColumns: DataColumn<CountryProdRow>[] = [
    {
      key: "hs_code",
      header: "HS code",
      render: (p) => <span className="num font-semibold text-[var(--brand)]">{p.hs_code}</span>,
      exportValue: (p) => p.hs_code,
    },
    {
      key: "title",
      header: "Description",
      render: (p) => <span className="text-[var(--ink)]">{p.title}</span>,
      exportValue: (p) => p.title,
    },
    {
      key: "sector",
      header: "Sector",
      render: (p) => <span className="text-[12px] text-[var(--muted)]">{p.sector}</span>,
      exportValue: (p) => p.sector,
    },
    {
      key: "value",
      header: "Trade value",
      align: "right",
      render: (p) => (
        <span className="num font-medium text-[var(--ink)]">
          {formatMoney(p.trade_value_usd, currency, fxRates, true)}
        </span>
      ),
      exportValue: (p) => p.trade_value_usd,
    },
    {
      key: "yoy",
      header: "YoY",
      align: "right",
      render: (p) => (
        <span
          className={`num inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-semibold ${
            p.yoy_growth_pct >= 0
              ? "bg-[#2F9E6E]/12 text-[#1E7550]"
              : "bg-[#D6564A]/12 text-[#A8382E]"
          }`}
        >
          {formatPct(p.yoy_growth_pct)}
        </span>
      ),
      exportValue: (p) => p.yoy_growth_pct,
    },
    {
      key: "period",
      header: "Period",
      align: "right",
      render: (p) => <span className="num text-[var(--muted)]">{p.period}</span>,
      exportValue: (p) => p.period,
    },
  ];

  const regionSlug = prof
    ? prof.country.region.toLowerCase().replace(/[^a-z0-9]+/g, "-")
    : "world";

  return (
    <AppShell
      title={prof ? `${prof.country.flag_emoji} ${prof.country.name} (${prof.country.iso2})` : `Country ${isoUpper}`}
      subtitle={
        prof
          ? `${prof.country.region} · ${prof.country.subregion || prof.country.income_level || prof.country.iso3}`
          : "Loading live country trade profile…"
      }
      activeSection="countries"
    >
      <div className="space-y-6 page-enter">
        <div className="flex flex-wrap items-center justify-between gap-3 text-[12.5px]">
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[var(--ink)] hover:border-[var(--brand)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Workspace
            </Link>
            {prof && (
              <Link
                href={`/regions/${encodeURIComponent(regionSlug)}`}
                className="inline-flex items-center gap-1 rounded-full border border-[var(--brand)]/30 bg-[var(--brand-soft)] px-3 py-1 font-medium text-[var(--brand)]"
              >
                <Globe2 className="h-3.5 w-3.5" />
                View {prof.country.region} region profile
              </Link>
            )}
          </div>

          <Button size="sm" variant="primary" loading={refreshMutation.isPending} onClick={() => refreshMutation.mutate()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh live Comtrade & Tariffs
          </Button>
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
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Tracked merchandise imports</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--ink)]">
                  {formatMoney(prof.total_imports_usd, currency, fxRates, true)}
                </div>
                <div className="text-[11.5px] text-[var(--muted)]">
                  UN Comtrade period {prof.period ?? "latest"}
                </div>
              </div>

              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Mean applied tariff</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--brand)]">
                  {prof.country.applied_tariff_mean_pct}%
                </div>
                <div className="text-[11.5px] text-[var(--muted)]">WTO / WDI weighted profile</div>
              </div>

              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Standard VAT / GST</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--ink)]">
                  {prof.country.standard_vat_pct}%
                </div>
                <div className="text-[11.5px] text-[var(--muted)]">
                  Local currency: {prof.country.currency} ·{" "}
                  <span className={fieldSourceLabel(prof.country.field_sources, "standard_vat_pct").verified ? "" : "text-[var(--warn,#b45309)]"}>
                    VAT: {fieldSourceLabel(prof.country.field_sources, "standard_vat_pct").text}
                  </span>
                </div>
              </div>

              <div className="stat-card p-5">
                <div className="text-[12px] text-[var(--muted)]">Ease of entry score</div>
                <div className="hero-metric mt-1 font-semibold text-[var(--good)]">
                  {prof.country.ease_of_entry_score}
                </div>
                <div className="text-[11.5px] text-[var(--muted)]">
                  Capital: {prof.country.capital_city || "—"}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="lg:col-span-7">
                {prof.top_products.length > 0 ? (
                  <EChartBox
                    title="Top imported HS products"
                    subtitle={`Converted to ${currency}`}
                    option={productsChartOption}
                    height={300}
                    csvRows={prof.top_products.map((p) => ({
                      hs_code: p.hs_code,
                      title: p.title,
                      sector: p.sector,
                      trade_value_usd: p.trade_value_usd,
                      yoy_growth_pct: p.yoy_growth_pct,
                      unit_value_usd: p.unit_value_usd ?? "",
                      period: p.period,
                    }))}
                    fileBaseName={`country-products-${isoUpper}`}
                  />
                ) : (
                  <Panel title="Top imported HS products">
                    <EmptyState
                      title="No HS observations ingested yet"
                      description={`Click Refresh above to pull UN Comtrade trade flows for ${prof.country.name}.`}
                    />
                  </Panel>
                )}
              </div>

              <div className="lg:col-span-5">
                <Panel title="Key export partners" subtitle="Click any trading partner to inspect Opportunity Verdict">
                  {prof.trade_partners.length === 0 ? (
                    <EmptyState
                      title="No partner rows ingested yet"
                      description={`No bilateral exporter rows yet for ${prof.country.iso2}.`}
                    />
                  ) : (
                    <div className="space-y-2.5">
                      {prof.trade_partners.map((tp, idx) => (
                        <div
                          key={`${tp.iso2}-${idx}`}
                          className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 px-3.5 py-2.5"
                        >
                          <button
                            type="button"
                            onClick={() => openCountryDrawer(tp.iso2)}
                            className="flex items-center gap-2 font-semibold text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
                          >
                            <span>{tp.flag_emoji}</span>
                            <span>{tp.name}</span>
                            <span className="text-[11px] text-[var(--muted)]">(HS {tp.hs_code})</span>
                          </button>
                          <span className="num text-[13px] font-semibold text-[var(--brand)]">
                            {formatMoney(tp.export_value_usd, currency, fxRates, true)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </Panel>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <Panel title="Tracked tariff schedules" subtitle={`Import duties levied by ${prof.country.name}`}>
                {prof.tariffs.length === 0 ? (
                  <div className="py-6 text-[13px] text-[var(--muted)]">
                    Uses country-level applied mean tariff ({prof.country.applied_tariff_mean_pct}%).
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="tb-table">
                      <thead>
                        <tr className="text-left">
                          <th>HS code</th>
                          <th>Origin</th>
                          <th className="text-right">MFN</th>
                          <th className="text-right">Pref.</th>
                          <th>Agreement</th>
                        </tr>
                      </thead>
                      <tbody>
                        {prof.tariffs.map((t, idx) => (
                          <tr key={idx}>
                            <td className="num font-semibold text-[var(--ink)]">{t.hs_code}</td>
                            <td>{t.exporter_iso2}</td>
                            <td className="num text-right">{t.mfn_duty_pct}%</td>
                            <td className="num text-right font-semibold text-[var(--brand)]">
                              {t.preferential_duty_pct !== null ? `${t.preferential_duty_pct}%` : "—"}
                            </td>
                            <td className="text-[12px] text-[var(--muted)]">{t.agreement_name ?? "MFN"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>

              <Panel title="Trade agreements, risks & intelligence notes">
                <div className="space-y-4">
                  {prof.agreements.map((ag) => (
                    <div key={ag.id} className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--ink)]">{ag.name}</span>
                        <Badge tone={ag.status === "in_force" ? "positive" : "warning"}>
                          {ag.status}
                        </Badge>
                      </div>
                      <p className="mt-1 text-[12px] text-[var(--muted)]">{ag.summary}</p>
                    </div>
                  ))}

                  {[...prof.risks, ...prof.news].map((note) => (
                    <div key={note.id} className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 font-semibold text-[var(--ink)]">
                          <ShieldAlert className="h-3.5 w-3.5 text-[#E8A33D]" />
                          {note.title}
                        </span>
                        <Badge tone={note.severity === "risk" ? "risk" : "neutral"}>
                          {note.severity}
                        </Badge>
                      </div>
                      <p className="mt-1 text-[12px] text-[var(--muted)]">{note.summary}</p>
                      <div className="mt-1 text-[11px] text-[var(--muted)]">
                        {note.source} · {note.published_at}
                      </div>
                    </div>
                  ))}

                  {prof.agreements.length === 0 && prof.risks.length === 0 && prof.news.length === 0 && (
                    <div className="py-6 text-[13px] text-[var(--muted)]">
                      No special risk bulletins logged for {prof.country.name}.
                    </div>
                  )}
                </div>
              </Panel>
            </div>

            {prof.top_products.length > 0 && (
              <Panel title="Product import ledger">
                <DataTable
                  data={prof.top_products}
                  columns={productColumns}
                  rowKey={(p) => `${p.hs_code}-${p.period}`}
                  exportTitle={`Country Imports ${isoUpper}`}
                />
              </Panel>
            )}
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
