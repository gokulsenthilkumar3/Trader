"use client";

import { Fragment, useMemo, useState } from "react";
import { Button, Panel, StatusBadge, inputClass } from "@/components/ui";
import type {
  MarketOpportunityResult,
  OpportunitySearchResponse,
  ProductIntelligenceResponse,
} from "@/lib/types";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Info, SlidersHorizontal } from "lucide-react";

interface OpportunityTabProps {
  data: OpportunitySearchResponse | null;
  productIntel: ProductIntelligenceResponse | null;
  loading: boolean;
  selectedCompare: string[];
  onToggleCompare: (iso2: string) => void;
  onSimulateLandedCost: (market: MarketOpportunityResult) => void;
}

type SortKey =
  | "overall_priority_score"
  | "import_value_usd"
  | "yoy_growth_pct"
  | "effective_duty_pct"
  | "estimated_landed_unit_cost_usd"
  | "margin_pct";

export function OpportunityTab({
  data,
  productIntel,
  loading,
  selectedCompare,
  onToggleCompare,
  onSimulateLandedCost,
}: OpportunityTabProps) {
  const [sortKey, setSortKey] = useState<SortKey>("overall_priority_score");
  const [sortAsc, setSortAsc] = useState(false);
  const [ftaOnly, setFtaOnly] = useState(false);
  const [searchFilter, setSearchFilter] = useState("");
  const [expandedIso, setExpandedIso] = useState<string | null>(null);
  const [showSubScores, setShowSubScores] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 6;

  const filteredAndSorted = useMemo(() => {
    if (!data) return [];
    const term = searchFilter.trim().toLowerCase();
    const list = data.results.filter((r) => {
      if (ftaOnly && r.agreement_status !== "in_force") return false;
      if (term && !r.country_name.toLowerCase().includes(term) && !r.country_iso2.toLowerCase().includes(term)) {
        return false;
      }
      return true;
    });
    list.sort((a, b) => {
      const getVal = (item: MarketOpportunityResult) => {
        switch (sortKey) {
          case "import_value_usd":
            return item.import_value_usd;
          case "yoy_growth_pct":
            return item.yoy_growth_pct;
          case "effective_duty_pct":
            return item.effective_duty_pct;
          case "estimated_landed_unit_cost_usd":
            return item.scores.estimated_landed_unit_cost_usd;
          case "margin_pct":
            return item.scores.margin_pct;
          default:
            return item.scores.overall_priority_score;
        }
      };
      const diff = getVal(a) - getVal(b);
      return sortAsc ? diff : -diff;
    });
    return list;
  }, [data, ftaOnly, searchFilter, sortKey, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(filteredAndSorted.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedRows = filteredAndSorted.slice((safePage - 1) * pageSize, safePage * pageSize);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc((v) => !v);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  if (loading) {
    return (
      <Panel>
        <div className="py-10 text-center text-[13px] text-[#687887]">
          Loading market opportunity ranking and trade flows...
        </div>
      </Panel>
    );
  }

  if (!data) return null;

  const comparedMarkets = data.results.filter((r) => selectedCompare.includes(r.country_iso2));
  const SortIcon = ({ col }: { col: SortKey }) =>
    sortKey === col ? (
      sortAsc ? (
        <ArrowUp className="inline h-3 w-3 text-[#37688A]" />
      ) : (
        <ArrowDown className="inline h-3 w-3 text-[#37688A]" />
      )
    ) : null;

  return (
    <div className="space-y-4">
      {/* Compact Enterprise Metric Strip */}
      <div className="grid grid-cols-2 divide-y divide-[#E1E6E8] rounded-lg border border-[#E1E6E8] bg-white md:grid-cols-4 md:divide-x md:divide-y-0">
        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
            Top Destination
          </div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-[18px] font-semibold text-[#263746]">
              {data.results[0]?.country_name ?? "—"}
            </span>
            <span className="tabular-nums text-[12px] font-medium text-[#37688A]">
              {data.results[0]?.scores.overall_priority_score ?? "—"}/100
            </span>
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
            Global Import Demand
          </div>
          <div className="mt-1 flex items-baseline gap-2 tabular-nums">
            <span className="text-[18px] font-semibold text-[#263746]">
              $
              {(
                (productIntel?.global_import_value_usd ??
                  data.results.reduce((acc, r) => acc + r.import_value_usd, 0)) / 1e9
              ).toFixed(2)}
              B
            </span>
            <span className="text-[12px] text-[#687887]">
              Avg ${productIntel?.avg_global_unit_value_usd.toFixed(2) ?? "—"}
            </span>
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
            Best Estimated Margin
          </div>
          <div className="mt-1 flex items-baseline gap-2 tabular-nums">
            <span className="text-[18px] font-semibold text-[#438675]">
              {Math.max(...data.results.map((r) => r.scores.margin_pct), 0).toFixed(1)}%
            </span>
            <span className="text-[12px] text-[#687887]">vs unit benchmark</span>
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
            FTA Coverage ({data.origin_country})
          </div>
          <div className="mt-1 flex items-baseline gap-2 tabular-nums">
            <span className="text-[18px] font-semibold text-[#263746]">
              {data.results.filter((r) => r.agreement_status === "in_force").length} in force
            </span>
            <span className="text-[12px] text-[#C18A45]">
              {
                data.results.filter((r) => r.agreement_status === "signed_pending_ratification")
                  .length
              }{" "}
              pending
            </span>
          </div>
        </div>
      </div>

      {/* Main Opportunity Ranking Table (Priority #1) */}
      <Panel
        noPadding
        title={`Market opportunity ranking — HS ${data.hs_code}`}
        subtitle={data.hs_title}
        actions={
          <>
            <input
              type="text"
              placeholder="Filter country..."
              value={searchFilter}
              onChange={(e) => {
                setSearchFilter(e.target.value);
                setPage(1);
              }}
              className={`${inputClass} w-40`}
            />
            <Button
              size="sm"
              variant={ftaOnly ? "primary" : "secondary"}
              onClick={() => {
                setFtaOnly((v) => !v);
                setPage(1);
              }}
            >
              Active FTA only
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setShowSubScores((v) => !v)}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {showSubScores ? "Hide sub-scores" : "Show sub-scores"}
            </Button>
          </>
        }
      >
        <div className="max-h-[520px] overflow-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead className="sticky top-0 z-10 border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] font-semibold uppercase tracking-wide text-[#687887]">
              <tr className="h-10">
                <th className="w-10 px-3">Cmp</th>
                <th className="w-8 px-1" />
                <th className="px-3">Destination</th>
                <th
                  onClick={() => toggleSort("import_value_usd")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  Imports <SortIcon col="import_value_usd" />
                </th>
                <th
                  onClick={() => toggleSort("yoy_growth_pct")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  YoY <SortIcon col="yoy_growth_pct" />
                </th>
                <th
                  onClick={() => toggleSort("effective_duty_pct")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  Eff. Duty <SortIcon col="effective_duty_pct" />
                </th>
                <th
                  onClick={() => toggleSort("estimated_landed_unit_cost_usd")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  Landed / Unit <SortIcon col="estimated_landed_unit_cost_usd" />
                </th>
                <th className="px-3 text-right">Benchmark</th>
                <th
                  onClick={() => toggleSort("margin_pct")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  Margin <SortIcon col="margin_pct" />
                </th>
                {showSubScores && (
                  <th className="px-3 text-center">Mkt / Feas / Prof</th>
                )}
                <th
                  onClick={() => toggleSort("overall_priority_score")}
                  className="cursor-pointer select-none px-3 text-right hover:text-[#263746]"
                >
                  Score <SortIcon col="overall_priority_score" />
                </th>
                <th className="px-3">Provenance</th>
                <th className="px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E1E6E8]">
              {pagedRows.length === 0 ? (
                <tr>
                  <td colSpan={13} className="px-4 py-8 text-center text-[13px] text-[#687887]">
                    No markets match your current filter.
                  </td>
                </tr>
              ) : (
                pagedRows.map((r) => {
                  const isChecked = selectedCompare.includes(r.country_iso2);
                  const isExpanded = expandedIso === r.country_iso2;
                  return (
                    <Fragment key={r.country_iso2}>
                      <tr className="h-12 transition-colors duration-150 hover:bg-[#F4F5F3]/70">
                        <td className="px-3">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => onToggleCompare(r.country_iso2)}
                            className="h-4 w-4 rounded border-[#CBD5DC] accent-[#37688A]"
                            aria-label={`Compare ${r.country_name}`}
                          />
                        </td>
                        <td className="px-1">
                          <button
                            onClick={() =>
                              setExpandedIso(isExpanded ? null : r.country_iso2)
                            }
                            aria-label={`Expand ${r.country_name} details`}
                            className="rounded p-1 text-[#687887] hover:bg-[#ECEFEF] hover:text-[#263746]"
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </td>
                        <td className="px-3">
                          <div className="font-medium text-[#263746]">
                            {r.country_name}{" "}
                            <span className="text-[11px] font-normal text-[#687887]">
                              {r.country_iso2}
                            </span>
                          </div>
                          <div className="text-[11px] text-[#687887]">
                            {r.agreement_name ?? "MFN Regime"}
                          </div>
                        </td>
                        <td className="px-3 text-right tabular-nums text-[#263746]">
                          ${(r.import_value_usd / 1e6).toFixed(1)}M
                        </td>
                        <td className="px-3 text-right tabular-nums font-medium text-[#438675]">
                          +{r.yoy_growth_pct.toFixed(1)}%
                        </td>
                        <td className="px-3 text-right tabular-nums">
                          <span
                            className={
                              r.effective_duty_pct < r.mfn_duty_pct
                                ? "font-medium text-[#438675]"
                                : "text-[#263746]"
                            }
                          >
                            {r.effective_duty_pct.toFixed(1)}%
                          </span>
                          {r.effective_duty_pct < r.mfn_duty_pct && (
                            <span className="ml-1 text-[11px] text-[#687887] line-through">
                              {r.mfn_duty_pct}%
                            </span>
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums text-[#263746]">
                          ${r.scores.estimated_landed_unit_cost_usd.toFixed(2)}
                        </td>
                        <td className="px-3 text-right tabular-nums text-[#37688A]">
                          ${r.benchmark_unit_value_usd.toFixed(2)}
                        </td>
                        <td className="px-3 text-right tabular-nums font-medium text-[#438675]">
                          {r.scores.margin_pct.toFixed(1)}%
                        </td>
                        {showSubScores && (
                          <td className="px-3 text-center tabular-nums text-[12px] text-[#687887]">
                            {r.scores.market_attractiveness} / {r.scores.trade_feasibility} /{" "}
                            {r.scores.commercial_profitability_score}
                          </td>
                        )}
                        <td className="px-3 text-right">
                          <StatusBadge
                            tone={
                              r.scores.overall_priority_score >= 70
                                ? "positive"
                                : r.scores.overall_priority_score >= 55
                                ? "blue"
                                : "neutral"
                            }
                          >
                            {r.scores.overall_priority_score}
                          </StatusBadge>
                        </td>
                        <td className="px-3">
                          <StatusBadge
                            tone={r.data_status === "SEEDED_ILLUSTRATIVE" ? "warning" : "positive"}
                          >
                            {r.data_status === "SEEDED_ILLUSTRATIVE" ? "Illustrative" : "Live"} ·{" "}
                            {r.classification_version}
                          </StatusBadge>
                        </td>
                        <td className="px-4 text-right">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => onSimulateLandedCost(r)}
                          >
                            Simulate
                          </Button>
                        </td>
                      </tr>

                      {isExpanded && (
                        <tr className="bg-[#F9FAFA]">
                          <td colSpan={13} className="px-6 py-3">
                            <div className="flex flex-col gap-2 text-[12px]">
                              <p className="text-[#263746]">{r.rationale}</p>
                              <div className="flex flex-wrap gap-1.5">
                                {r.signals.map((sig) => (
                                  <StatusBadge
                                    key={sig.code}
                                    tone={
                                      sig.severity === "positive"
                                        ? "positive"
                                        : sig.severity === "caution"
                                        ? "warning"
                                        : "risk"
                                    }
                                    title={sig.detail}
                                  >
                                    {sig.label}
                                  </StatusBadge>
                                ))}
                              </div>
                              <div className="text-[11px] text-[#687887]">
                                Source: {r.source} · Updated: {r.source_updated_at} · Customs
                                policy: {r.customs_disclosure_policy}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination & Disclaimer Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E1E6E8] bg-[#F9FAFA] px-4 py-2.5 text-[12px] text-[#687887]">
          <div className="flex items-center gap-1.5">
            <Info className="h-3.5 w-3.5 shrink-0" />
            <span>{data.data_disclaimer}</span>
          </div>
          <div className="flex items-center gap-2 tabular-nums">
            <span>
              Page {safePage} of {totalPages} ({filteredAndSorted.length} markets)
            </span>
            <Button
              size="sm"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Prev
            </Button>
            <Button
              size="sm"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </Button>
          </div>
        </div>
      </Panel>

      {/* Secondary Row: Historical Demand + Competitor Suppliers + Side-by-Side Comparison */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {productIntel && (
          <Panel
            noPadding
            className="lg:col-span-5"
            title={`Historical demand & unit value (HS ${productIntel.hs_code})`}
          >
            <table className="w-full border-collapse text-left text-[12px]">
              <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] uppercase text-[#687887]">
                <tr className="h-9">
                  <th className="px-4">Period</th>
                  <th className="px-4 text-right">Import Pool</th>
                  <th className="px-4 text-right">Avg Unit Value</th>
                  <th className="px-4 text-right">YoY</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E1E6E8]">
                {productIntel.yearly_trends.map((t) => (
                  <tr key={t.period} className="h-11 hover:bg-[#F4F5F3]/60">
                    <td className="px-4 font-medium text-[#263746]">{t.period}</td>
                    <td className="px-4 text-right tabular-nums text-[#263746]">
                      ${(t.total_import_value_usd / 1e9).toFixed(2)}B
                    </td>
                    <td className="px-4 text-right tabular-nums text-[#37688A]">
                      ${t.avg_unit_value_usd.toFixed(2)}/{productIntel.default_unit}
                    </td>
                    <td className="px-4 text-right tabular-nums font-medium text-[#438675]">
                      +{t.yoy_growth_pct}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        )}

        {productIntel && (
          <Panel
            noPadding
            className="lg:col-span-7"
            title="Top competitor exporting countries (2025)"
          >
            <table className="w-full border-collapse text-left text-[12px]">
              <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] uppercase text-[#687887]">
                <tr className="h-9">
                  <th className="px-4">Exporter</th>
                  <th className="px-4 text-right">Export Value</th>
                  <th className="px-4 text-right">Share</th>
                  <th className="px-4 text-right">Avg Unit Price</th>
                  <th className="px-4 text-right">YoY</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E1E6E8]">
                {productIntel.top_competitor_exporters.map((comp) => (
                  <tr key={comp.exporter_iso2} className="h-11 hover:bg-[#F4F5F3]/60">
                    <td className="px-4 font-medium text-[#263746]">
                      {comp.exporter_name}{" "}
                      <span className="text-[11px] font-normal text-[#687887]">
                        {comp.exporter_iso2}
                      </span>
                    </td>
                    <td className="px-4 text-right tabular-nums text-[#263746]">
                      ${(comp.export_value_usd / 1e9).toFixed(2)}B
                    </td>
                    <td className="px-4 text-right tabular-nums text-[#687887]">
                      {comp.market_share_pct}%
                    </td>
                    <td className="px-4 text-right tabular-nums text-[#37688A]">
                      ${comp.avg_export_unit_value_usd.toFixed(2)}
                    </td>
                    <td
                      className={`px-4 text-right tabular-nums font-medium ${
                        comp.yoy_growth_pct >= 0 ? "text-[#438675]" : "text-[#B75F5B]"
                      }`}
                    >
                      {comp.yoy_growth_pct >= 0 ? "+" : ""}
                      {comp.yoy_growth_pct}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        )}
      </div>

      {/* Side-by-Side Comparison Panel */}
      {comparedMarkets.length > 0 && (
        <Panel
          noPadding
          title={`Market comparison (${comparedMarkets.length} selected)`}
          subtitle="Select checkboxes in the ranking table to compare destinations side by side"
        >
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] uppercase text-[#687887]">
                <tr className="h-10">
                  <th className="px-4">Metric</th>
                  {comparedMarkets.map((m) => (
                    <th key={m.country_iso2} className="px-4 text-right">
                      {m.country_name} ({m.country_iso2})
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E1E6E8] tabular-nums">
                <tr className="h-11">
                  <td className="px-4 font-medium text-[#687887]">Import Demand</td>
                  {comparedMarkets.map((m) => (
                    <td key={m.country_iso2} className="px-4 text-right text-[#263746]">
                      ${(m.import_value_usd / 1e6).toFixed(1)}M
                    </td>
                  ))}
                </tr>
                <tr className="h-11">
                  <td className="px-4 font-medium text-[#687887]">YoY Growth</td>
                  {comparedMarkets.map((m) => (
                    <td key={m.country_iso2} className="px-4 text-right text-[#438675]">
                      +{m.yoy_growth_pct}%
                    </td>
                  ))}
                </tr>
                <tr className="h-11">
                  <td className="px-4 font-medium text-[#687887]">Effective Duty</td>
                  {comparedMarkets.map((m) => (
                    <td key={m.country_iso2} className="px-4 text-right text-[#263746]">
                      {m.effective_duty_pct}% ({m.agreement_name ?? "MFN"})
                    </td>
                  ))}
                </tr>
                <tr className="h-11">
                  <td className="px-4 font-medium text-[#687887]">Est. Landed / Unit</td>
                  {comparedMarkets.map((m) => (
                    <td key={m.country_iso2} className="px-4 text-right font-medium text-[#263746]">
                      ${m.scores.estimated_landed_unit_cost_usd.toFixed(2)}
                    </td>
                  ))}
                </tr>
                <tr className="h-11">
                  <td className="px-4 font-medium text-[#687887]">Est. Total Profit</td>
                  {comparedMarkets.map((m) => (
                    <td key={m.country_iso2} className="px-4 text-right font-semibold text-[#438675]">
                      ${m.scores.estimated_total_profit_usd.toLocaleString()}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
