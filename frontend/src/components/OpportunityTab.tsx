"use client";

import type {
  MarketOpportunityResult,
  OpportunitySearchResponse,
  ProductIntelligenceResponse,
} from "@/lib/types";
import { AlertTriangle, BarChart3, CheckCircle2, Globe2, Info, TrendingUp } from "lucide-react";

interface OpportunityTabProps {
  data: OpportunitySearchResponse | null;
  productIntel: ProductIntelligenceResponse | null;
  loading: boolean;
  selectedCompare: string[];
  onToggleCompare: (iso2: string) => void;
  onSimulateLandedCost: (market: MarketOpportunityResult) => void;
}

export function OpportunityTab({
  data,
  productIntel,
  loading,
  selectedCompare,
  onToggleCompare,
  onSimulateLandedCost,
}: OpportunityTabProps) {
  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
        Running 3-pillar Opportunity Scoring &amp; 10 Hidden Signal detectors...
      </div>
    );
  }

  if (!data) return null;

  const comparedMarkets = data.results.filter((r) => selectedCompare.includes(r.country_iso2));
  const maxTrendImport = Math.max(
    ...(productIntel?.yearly_trends.map((t) => t.total_import_value_usd) ?? [1]),
    1
  );

  return (
    <div className="space-y-6">
      {/* Screen 1: Top KPI Summary Bar */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Top Opportunity
          </div>
          <div className="mt-1 text-2xl font-semibold text-sky-400">
            {data.results[0]?.country_name ?? "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Score {data.results[0]?.scores.overall_priority_score ?? "—"}/100
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Global Import Demand
          </div>
          <div className="mt-1 text-2xl font-semibold text-emerald-400">
            $
            {(
              (productIntel?.global_import_value_usd ??
                data.results.reduce((acc, r) => acc + r.import_value_usd, 0)) / 1e9
            ).toFixed(2)}
            B
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Avg unit value ${productIntel?.avg_global_unit_value_usd.toFixed(2) ?? "—"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Best Estimated Margin
          </div>
          <div className="mt-1 text-2xl font-semibold text-amber-300">
            {Math.max(...data.results.map((r) => r.scores.margin_pct), 0).toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Spread vs aggregated import unit value
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Active FTA Markets
          </div>
          <div className="mt-1 text-2xl font-semibold text-indigo-300">
            {data.results.filter((r) => r.agreement_status === "in_force").length}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {data.results.filter((r) => r.agreement_status === "signed_pending_ratification").length}{" "}
            signed awaiting ratification
          </div>
        </div>
      </div>

      {/* Screen 2: Product Explorer — Yearly Trends & Top Competitor Exporters */}
      {productIntel && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-5">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <BarChart3 className="h-4 w-4 text-sky-400" />
              Demand &amp; Unit-Value Trend (HS {productIntel.hs_code})
            </h3>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Historical import pool and average import unit value
            </p>
            <div className="mt-4 space-y-3">
              {productIntel.yearly_trends.map((t) => {
                const pct = Math.max(8, Math.round((t.total_import_value_usd / maxTrendImport) * 100));
                return (
                  <div key={t.period} className="space-y-1 text-xs">
                    <div className="flex justify-between font-mono text-[11px]">
                      <span className="font-semibold text-slate-200">{t.period}</span>
                      <span className="text-slate-300">
                        ${(t.total_import_value_usd / 1e9).toFixed(2)}B · ${t.avg_unit_value_usd}/
                        {productIntel.default_unit} (+{t.yoy_growth_pct}%)
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-sky-500 to-emerald-400"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-7">
            <h3 className="text-sm font-semibold text-slate-100">
              Top Competitor Exporting Countries (2025)
            </h3>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Compare India export pricing &amp; growth against global competing suppliers
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Exporter</th>
                    <th className="py-2 px-3 text-right">Export Value</th>
                    <th className="py-2 px-3 text-right">Share</th>
                    <th className="py-2 px-3 text-right">Avg Export Unit</th>
                    <th className="py-2 pl-3 text-right">YoY Growth</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {productIntel.top_competitor_exporters.map((comp) => (
                    <tr key={comp.exporter_iso2} className="hover:bg-slate-800/30">
                      <td className="py-2 pr-3 font-medium text-slate-100">
                        {comp.exporter_name}{" "}
                        <span className="text-[10px] text-slate-400">{comp.exporter_iso2}</span>
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-slate-200">
                        ${(comp.export_value_usd / 1e9).toFixed(2)}B
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-slate-300">
                        {comp.market_share_pct}%
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-sky-300">
                        ${comp.avg_export_unit_value_usd.toFixed(2)}
                      </td>
                      <td
                        className={`py-2 pl-3 text-right font-mono ${
                          comp.yoy_growth_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {comp.yoy_growth_pct >= 0 ? "+" : ""}
                        {comp.yoy_growth_pct}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Main Opportunity Ranking Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-5 py-3.5">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <TrendingUp className="h-4 w-4 text-sky-400" />
              Global Market Opportunity Ranking — HS {data.hs_code}
            </h2>
            <p className="text-xs text-slate-400">{data.hs_title}</p>
          </div>
          <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-[11px] text-slate-300">
            3-Score Model: Market (38%) + Feasibility (32%) + Profitability (30%)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Compare</th>
                <th className="px-4 py-3">Destination</th>
                <th className="px-4 py-3 text-right">Import Demand</th>
                <th className="px-4 py-3 text-right">YoY</th>
                <th className="px-4 py-3 text-right">Eff. Duty</th>
                <th className="px-4 py-3 text-right">Landed / Unit</th>
                <th className="px-4 py-3 text-right">Benchmark</th>
                <th className="px-4 py-3 text-center">Mkt / Feas / Prof</th>
                <th className="px-4 py-3 text-right">Overall</th>
                <th className="px-4 py-3">Hidden Opportunity Signals</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.results.map((r) => {
                const isChecked = selectedCompare.includes(r.country_iso2);
                return (
                  <tr key={r.country_iso2} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => onToggleCompare(r.country_iso2)}
                        className="h-4 w-4 rounded border-slate-600 bg-slate-800 text-sky-500"
                        aria-label={`Compare ${r.country_name}`}
                      />
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-100">
                        {r.country_name}{" "}
                        <span className="ml-1 text-[10px] font-normal text-slate-400">
                          {r.country_iso2}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {r.agreement_name ?? "MFN Regime"}
                      </div>
                      <div className="mt-0.5 font-mono text-[9px] text-amber-300/80">
                        {r.data_status} · {r.classification_version} · {r.source_updated_at}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-200">
                      ${(r.import_value_usd / 1e6).toFixed(1)}M
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-emerald-400">
                      +{r.yoy_growth_pct.toFixed(1)}%
                    </td>
                    <td className="px-4 py-3 text-right font-mono">
                      <span
                        className={
                          r.effective_duty_pct < r.mfn_duty_pct
                            ? "text-emerald-400"
                            : "text-slate-200"
                        }
                      >
                        {r.effective_duty_pct.toFixed(1)}%
                      </span>
                      {r.effective_duty_pct < r.mfn_duty_pct && (
                        <div className="text-[10px] text-slate-500 line-through">
                          MFN {r.mfn_duty_pct}%
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-100">
                      ${r.scores.estimated_landed_unit_cost_usd.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-sky-300">
                      ${r.benchmark_unit_value_usd.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-center font-mono text-[11px] text-slate-300">
                      {r.scores.market_attractiveness} / {r.scores.trade_feasibility} /{" "}
                      {r.scores.commercial_profitability_score}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="inline-flex rounded-md bg-sky-500/15 px-2 py-0.5 font-mono font-semibold text-sky-300">
                        {r.scores.overall_priority_score}
                      </span>
                    </td>
                    <td className="max-w-xs px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {r.signals.slice(0, 4).map((sig) => (
                          <span
                            key={sig.code}
                            title={sig.detail}
                            className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                              sig.severity === "positive"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : sig.severity === "caution"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-rose-500/15 text-rose-300"
                            }`}
                          >
                            {sig.severity === "positive" ? (
                              <CheckCircle2 className="h-2.5 w-2.5" />
                            ) : (
                              <AlertTriangle className="h-2.5 w-2.5" />
                            )}
                            {sig.label}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => onSimulateLandedCost(r)}
                        className="rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-300 transition hover:bg-sky-500/20"
                      >
                        Simulate Cost
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="flex items-center gap-2 border-t border-slate-800 bg-slate-950/60 px-5 py-2.5 text-[11px] text-slate-400">
          <Info className="h-3.5 w-3.5 shrink-0 text-slate-500" />
          <span>{data.data_disclaimer}</span>
        </div>
      </div>

      {/* Screen 3: Side-by-Side Country Comparison */}
      {comparedMarkets.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Globe2 className="h-4 w-4 text-sky-400" />
            Side-by-Side Market Comparison ({comparedMarkets.length} selected)
          </h3>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {comparedMarkets.map((m) => (
              <div
                key={m.country_iso2}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-100">
                    {m.country_name} ({m.country_iso2})
                  </span>
                  <span className="font-mono text-sky-400">
                    Score {m.scores.overall_priority_score}
                  </span>
                </div>
                <dl className="mt-3 space-y-1.5 text-slate-300">
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Import Value</dt>
                    <dd className="font-mono">${(m.import_value_usd / 1e6).toFixed(1)}M</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">YoY Growth</dt>
                    <dd className="font-mono text-emerald-400">+{m.yoy_growth_pct}%</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Effective Duty</dt>
                    <dd className="font-mono">{m.effective_duty_pct}%</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Est. Landed / Unit</dt>
                    <dd className="font-mono">${m.scores.estimated_landed_unit_cost_usd}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Est. Total Profit</dt>
                    <dd className="font-mono text-emerald-300">
                      ${m.scores.estimated_total_profit_usd.toLocaleString()}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Customs Data Policy</dt>
                    <dd className="font-mono text-[11px]">{m.customs_disclosure_policy}</dd>
                  </div>
                </dl>
                <p className="mt-3 border-t border-slate-800 pt-2 text-[11px] text-slate-400">
                  {m.rationale}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
