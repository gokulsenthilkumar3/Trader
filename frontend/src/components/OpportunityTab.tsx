"use client";

import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Button, Panel, SkeletonRows, StatusBadge, useCountUp } from "@/components/ui";
import type {
  MarketOpportunityResult,
  OpportunitySearchResponse,
  ProductIntelligenceResponse,
} from "@/lib/types";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Info, Search, SlidersHorizontal } from "lucide-react";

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
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Cmd+K / Ctrl+K shortcut focuses country search
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const filteredAndSorted = useMemo(() => {
    if (!data) return [];
    const term = searchFilter.trim().toLowerCase();
    const list = data.results.filter((r) => {
      if (ftaOnly && r.agreement_status !== "in_force") return false;
      if (
        term &&
        !r.country_name.toLowerCase().includes(term) &&
        !r.country_iso2.toLowerCase().includes(term)
      ) {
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

  // Animated count-up metrics
  const topScoreTarget = data?.results[0]?.scores.overall_priority_score ?? 0;
  const demandTargetB =
    (productIntel?.global_import_value_usd ??
      data?.results.reduce((acc, r) => acc + r.import_value_usd, 0) ??
      0) / 1e9;
  const bestMarginTarget = data ? Math.max(...data.results.map((r) => r.scores.margin_pct), 0) : 0;
  const ftaInForceTarget = data
    ? data.results.filter((r) => r.agreement_status === "in_force").length
    : 0;

  const animScore = useCountUp(topScoreTarget);
  const animDemand = useCountUp(demandTargetB);
  const animMargin = useCountUp(bestMarginTarget);
  const animFta = useCountUp(ftaInForceTarget);

  if (loading) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="stat-card p-4">
              <div className="skeleton h-3 w-24" />
              <div className="skeleton mt-3 h-7 w-28" />
            </div>
          ))}
        </div>
        <SkeletonRows rows={6} />
      </div>
    );
  }

  if (!data) return null;

  const comparedMarkets = data.results.filter((r) => selectedCompare.includes(r.country_iso2));
  const SortIcon = ({ col }: { col: SortKey }) =>
    sortKey === col ? (
      sortAsc ? (
        <ArrowUp className="inline h-3 w-3 text-[#0F766E]" />
      ) : (
        <ArrowDown className="inline h-3 w-3 text-[#0F766E]" />
      )
    ) : null;

  return (
    <div className="space-y-6">
      {/* Stat Cards with Count-Up & Lift Hover */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <div className="stat-card px-5 py-4">
          <div className="text-[12px] font-medium text-[#6B7280]">Top destination</div>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="font-serif text-[21px] font-semibold text-[#1F2933]">
              {data.results[0]?.country_name ?? "—"}
            </span>
            <span className="num text-[13px] font-semibold text-[#0F766E]">
              {animScore.toFixed(1)}/100
            </span>
          </div>
        </div>

        <div className="stat-card px-5 py-4">
          <div className="text-[12px] font-medium text-[#6B7280]">Global import demand</div>
          <div className="mt-1.5 flex items-baseline gap-2 num">
            <span className="font-serif text-[21px] font-semibold text-[#1F2933]">
              ${animDemand.toFixed(2)}B
            </span>
            <span className="text-[12.5px] text-[#6B7280]">
              Avg ${productIntel?.avg_global_unit_value_usd.toFixed(2) ?? "—"}
            </span>
          </div>
        </div>

        <div className="stat-card px-5 py-4">
          <div className="text-[12px] font-medium text-[#6B7280]">Best estimated margin</div>
          <div className="mt-1.5 flex items-baseline gap-2 num">
            <span className="font-serif text-[21px] font-semibold text-[#2F9E6E]">
              {animMargin.toFixed(1)}%
            </span>
            <span className="text-[12.5px] text-[#6B7280]">vs unit benchmark</span>
          </div>
        </div>

        <div className="stat-card px-5 py-4">
          <div className="text-[12px] font-medium text-[#6B7280]">
            Active FTAs ({data.origin_country})
          </div>
          <div className="mt-1.5 flex items-baseline gap-2 num">
            <span className="font-serif text-[21px] font-semibold text-[#1F2933]">
              {Math.round(animFta)} in force
            </span>
            <span className="text-[12.5px] font-medium text-[#9A6312]">
              {
                data.results.filter((r) => r.agreement_status === "signed_pending_ratification")
                  .length
              }{" "}
              pending
            </span>
          </div>
        </div>
      </div>

      {/* Main Opportunity Ranking Table (Floating Rows, No All-Caps Headers) */}
      <Panel
        flat
        noPadding
        title={`Market opportunity ranking · HS ${data.hs_code}`}
        subtitle={data.hs_title}
        actions={
          <>
            <div className="search-wrap flex items-center gap-2 rounded-xl border border-[#E8E1D6] bg-white px-3 py-1.5">
              <Search className="h-3.5 w-3.5 shrink-0 text-[#6B7280]" />
              <input
                ref={searchInputRef}
                type="text"
                placeholder="Search countries…"
                value={searchFilter}
                onChange={(e) => {
                  setSearchFilter(e.target.value);
                  setPage(1);
                }}
                className="w-full bg-transparent text-[13px] text-[#1F2933] placeholder:text-[#6B7280] focus:outline-none"
              />
              <kbd className="hidden rounded border border-[#E8E1D6] bg-[#F3EEE6] px-1.5 py-0.5 text-[10px] font-medium text-[#6B7280] sm:inline">
                ⌘K
              </kbd>
            </div>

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
              {showSubScores ? "Compact" : "Sub-scores"}
            </Button>
          </>
        }
      >
        <div className="overflow-x-auto">
          <table className="tb-table text-left text-[13px]">
            <thead>
              <tr>
                <th className="w-10">Cmp</th>
                <th className="w-8" />
                <th>Destination</th>
                <th
                  onClick={() => toggleSort("import_value_usd")}
                  className="cursor-pointer select-none text-right hover:text-[#1F2933]"
                >
                  Imports <SortIcon col="import_value_usd" />
                </th>
                <th
                  onClick={() => toggleSort("yoy_growth_pct")}
                  className="cursor-pointer select-none text-right hover:text-[#1F2933]"
                >
                  YoY <SortIcon col="yoy_growth_pct" />
                </th>
                <th
                  onClick={() => toggleSort("effective_duty_pct")}
                  className="cursor-pointer select-none text-right hover:text-[#1F2933]"
                >
                  Duty <SortIcon col="effective_duty_pct" />
                </th>
                <th
                  onClick={() => toggleSort("estimated_landed_unit_cost_usd")}
                  className="cursor-pointer select-none text-right hover:text-[#1F2933]"
                >
                  Landed / unit <SortIcon col="estimated_landed_unit_cost_usd" />
                </th>
                <th className="text-right">Benchmark</th>
                <th
                  onClick={() => toggleSort("margin_pct")}
                  className="cursor-pointer select-none text-right hover:text-[#1F2933]"
                >
                  Margin <SortIcon col="margin_pct" />
                </th>
                {showSubScores && <th className="text-center">Mkt / Feas / Prof</th>}
                <th
                  onClick={() => toggleSort("overall_priority_score")}
                  className="cursor-pointer select-none hover:text-[#1F2933]"
                >
                  Score <SortIcon col="overall_priority_score" />
                </th>
                <th className="text-center">Source</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {pagedRows.length === 0 ? (
                <tr>
                  <td colSpan={13} className="py-8 text-center text-[13px] text-[#6B7280]">
                    No markets match your current filter.
                  </td>
                </tr>
              ) : (
                pagedRows.map((r) => {
                  const isChecked = selectedCompare.includes(r.country_iso2);
                  const isExpanded = expandedIso === r.country_iso2;
                  const marginPositive = r.scores.margin_pct >= 0;
                  const yoyPositive = r.yoy_growth_pct >= 0;
                  const provenanceTooltip = `${
                    r.data_status === "SEEDED_ILLUSTRATIVE"
                      ? "Illustrative benchmark dataset"
                      : "Live ingested official dataset"
                  } · ${r.classification_version} · Source: ${r.source} · Updated ${r.source_updated_at}`;

                  return (
                    <Fragment key={r.country_iso2}>
                      <tr className="rise-row">
                        <td>
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => onToggleCompare(r.country_iso2)}
                            className="h-4 w-4 rounded border-[#E8E1D6] accent-[#0F766E]"
                            aria-label={`Compare ${r.country_name}`}
                          />
                        </td>
                        <td>
                          <button
                            onClick={() => setExpandedIso(isExpanded ? null : r.country_iso2)}
                            aria-label={`Expand ${r.country_name} details`}
                            className="rounded-full p-1 text-[#6B7280] transition hover:bg-[#F3EEE6] hover:text-[#1F2933]"
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </td>
                        <td>
                          <div className="font-semibold text-[#1F2933]">
                            {r.country_name}{" "}
                            <span className="text-[11px] font-normal text-[#6B7280]">
                              {r.country_iso2}
                            </span>
                          </div>
                          <div className="text-[11.5px] text-[#6B7280]">
                            {r.agreement_name ?? "MFN regime"}
                          </div>
                        </td>
                        <td className="num text-right font-medium text-[#1F2933]">
                          ${(r.import_value_usd / 1e6).toFixed(1)}M
                        </td>
                        <td className="num text-right">
                          <span
                            className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11.5px] font-semibold ${
                              yoyPositive
                                ? "bg-[#2F9E6E]/12 text-[#1E7550]"
                                : "bg-[#D6564A]/12 text-[#A8382E]"
                            }`}
                          >
                            {yoyPositive ? "▲" : "▼"}
                            {Math.abs(r.yoy_growth_pct).toFixed(1)}%
                          </span>
                        </td>
                        <td className="num text-right">
                          <span
                            className={
                              r.effective_duty_pct < r.mfn_duty_pct
                                ? "font-semibold text-[#2F9E6E]"
                                : "text-[#1F2933]"
                            }
                          >
                            {r.effective_duty_pct.toFixed(1)}%
                          </span>
                          {r.effective_duty_pct < r.mfn_duty_pct && (
                            <span className="ml-1 text-[11px] text-[#6B7280] line-through">
                              {r.mfn_duty_pct}%
                            </span>
                          )}
                        </td>
                        <td className="num text-right text-[#1F2933]">
                          ${r.scores.estimated_landed_unit_cost_usd.toFixed(2)}
                        </td>
                        <td className="num text-right font-medium text-[#0F766E]">
                          ${r.benchmark_unit_value_usd.toFixed(2)}
                        </td>
                        <td className="num text-right">
                          <span
                            className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11.5px] font-semibold ${
                              marginPositive
                                ? "bg-[#2F9E6E]/12 text-[#1E7550]"
                                : "bg-[#D6564A]/12 text-[#A8382E]"
                            }`}
                          >
                            {marginPositive ? "▲" : "▼"}
                            {Math.abs(r.scores.margin_pct).toFixed(1)}%
                          </span>
                        </td>
                        {showSubScores && (
                          <td className="num text-center text-[12px] text-[#6B7280]">
                            {r.scores.market_attractiveness} / {r.scores.trade_feasibility} /{" "}
                            {r.scores.commercial_profitability_score}
                          </td>
                        )}
                        <td>
                          <div className="flex items-center gap-2">
                            <div className="h-2 w-16 overflow-hidden rounded-full bg-[#F3EEE6]">
                              <div
                                className="score-fill h-full rounded-full bg-[#0F766E]"
                                style={{
                                  width: `${Math.min(100, Math.max(0, r.scores.overall_priority_score))}%`,
                                }}
                              />
                            </div>
                            <span className="num text-[12.5px] font-semibold text-[#1F2933]">
                              {r.scores.overall_priority_score.toFixed(1)}
                            </span>
                          </div>
                        </td>
                        <td className="text-center">
                          <span
                            title={provenanceTooltip}
                            className={`inline-flex h-7 w-7 cursor-help items-center justify-center rounded-full border ${
                              r.data_status === "SEEDED_ILLUSTRATIVE"
                                ? "border-[#E8A33D]/40 bg-[#E8A33D]/12 text-[#9A6312]"
                                : "border-[#2F9E6E]/35 bg-[#2F9E6E]/12 text-[#1E7550]"
                            }`}
                          >
                            <Info className="h-3.5 w-3.5" />
                          </span>
                        </td>
                        <td className="text-right">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => onSimulateLandedCost(r)}
                          >
                            Simulate
                          </Button>
                        </td>
                      </tr>

                      {isExpanded && (
                        <tr>
                          <td colSpan={13} className="!bg-[#F3EEE6]/55 !px-6 !py-3.5">
                            <div className="flex flex-col gap-2 text-[12.5px]">
                              <p className="text-[#1F2933]">{r.rationale}</p>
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
                              <div className="text-[11.5px] text-[#6B7280]">
                                {provenanceTooltip} · Customs policy: {r.customs_disclosure_policy}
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

        {/* Round Numbered Pagination & Calm Footer */}
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3 px-1 pt-1 text-[12px] text-[#6B7280]">
          <div className="flex items-center gap-1.5">
            <Info className="h-3.5 w-3.5 shrink-0 text-[#0F766E]" />
            <span>{data.data_disclaimer}</span>
          </div>

          <div className="flex items-center gap-1.5">
            {Array.from({ length: totalPages }).map((_, idx) => {
              const pNum = idx + 1;
              return (
                <button
                  key={pNum}
                  aria-current={safePage === pNum ? "page" : undefined}
                  onClick={() => setPage(pNum)}
                  className="page-btn num"
                >
                  {pNum}
                </button>
              );
            })}
          </div>
        </div>
      </Panel>

      {/* Historical Demand & Top Competitor Exporters */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {productIntel && (
          <Panel
            noPadding
            className="lg:col-span-5"
            title={`Historical demand · HS ${productIntel.hs_code}`}
            subtitle="Yearly import pool and average unit value"
          >
            <div className="p-3">
              <table className="tb-table text-left text-[12.5px]">
                <thead>
                  <tr>
                    <th>Period</th>
                    <th className="text-right">Import pool</th>
                    <th className="text-right">Avg unit value</th>
                    <th className="text-right">YoY</th>
                  </tr>
                </thead>
                <tbody>
                  {productIntel.yearly_trends.map((t) => (
                    <tr key={t.period}>
                      <td className="font-semibold text-[#1F2933]">{t.period}</td>
                      <td className="num text-right text-[#1F2933]">
                        ${(t.total_import_value_usd / 1e9).toFixed(2)}B
                      </td>
                      <td className="num text-right font-medium text-[#0F766E]">
                        ${t.avg_unit_value_usd.toFixed(2)}/{productIntel.default_unit}
                      </td>
                      <td className="num text-right font-semibold text-[#2F9E6E]">
                        ▲{t.yoy_growth_pct.toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}

        {productIntel && (
          <Panel
            noPadding
            className="lg:col-span-7"
            title="Top competitor exporting countries"
            subtitle="2025 export share, average pricing, and YoY momentum"
          >
            <div className="p-3">
              <table className="tb-table text-left text-[12.5px]">
                <thead>
                  <tr>
                    <th>Exporter</th>
                    <th className="text-right">Export value</th>
                    <th className="text-right">Share</th>
                    <th className="text-right">Avg unit price</th>
                    <th className="text-right">YoY</th>
                  </tr>
                </thead>
                <tbody>
                  {productIntel.top_competitor_exporters.map((comp) => {
                    const pos = comp.yoy_growth_pct >= 0;
                    return (
                      <tr key={comp.exporter_iso2}>
                        <td className="font-semibold text-[#1F2933]">
                          {comp.exporter_name}{" "}
                          <span className="text-[11px] font-normal text-[#6B7280]">
                            {comp.exporter_iso2}
                          </span>
                        </td>
                        <td className="num text-right text-[#1F2933]">
                          ${(comp.export_value_usd / 1e9).toFixed(2)}B
                        </td>
                        <td className="num text-right text-[#6B7280]">
                          {comp.market_share_pct.toFixed(1)}%
                        </td>
                        <td className="num text-right font-medium text-[#0F766E]">
                          ${comp.avg_export_unit_value_usd.toFixed(2)}
                        </td>
                        <td className="num text-right">
                          <span
                            className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                              pos
                                ? "bg-[#2F9E6E]/12 text-[#1E7550]"
                                : "bg-[#D6564A]/12 text-[#A8382E]"
                            }`}
                          >
                            {pos ? "▲" : "▼"}
                            {Math.abs(comp.yoy_growth_pct).toFixed(1)}%
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>

      {/* Sliding Comparison Panel */}
      {comparedMarkets.length > 0 && (
        <div className="slide-up-panel">
          <Panel
            noPadding
            title={`Market comparison (${comparedMarkets.length} selected)`}
            subtitle="Tick checkboxes in the ranking table to compare destinations side by side"
          >
            <div className="p-3">
              <table className="tb-table text-left text-[13px]">
                <thead>
                  <tr>
                    <th>Metric</th>
                    {comparedMarkets.map((m) => (
                      <th key={m.country_iso2} className="text-right">
                        {m.country_name} ({m.country_iso2})
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="num">
                  <tr>
                    <td className="font-medium text-[#6B7280]">Import demand</td>
                    {comparedMarkets.map((m) => (
                      <td key={m.country_iso2} className="text-right text-[#1F2933]">
                        ${(m.import_value_usd / 1e6).toFixed(1)}M
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="font-medium text-[#6B7280]">YoY growth</td>
                    {comparedMarkets.map((m) => (
                      <td key={m.country_iso2} className="text-right font-semibold text-[#2F9E6E]">
                        ▲{m.yoy_growth_pct.toFixed(1)}%
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="font-medium text-[#6B7280]">Effective duty</td>
                    {comparedMarkets.map((m) => (
                      <td key={m.country_iso2} className="text-right text-[#1F2933]">
                        {m.effective_duty_pct.toFixed(1)}% ({m.agreement_name ?? "MFN"})
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="font-medium text-[#6B7280]">Est. landed / unit</td>
                    {comparedMarkets.map((m) => (
                      <td key={m.country_iso2} className="text-right font-semibold text-[#1F2933]">
                        ${m.scores.estimated_landed_unit_cost_usd.toFixed(2)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="font-medium text-[#6B7280]">Est. total profit</td>
                    {comparedMarkets.map((m) => (
                      <td key={m.country_iso2} className="text-right font-semibold text-[#2F9E6E]">
                        ${m.scores.estimated_total_profit_usd.toLocaleString()}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </Panel>
        </div>
      )}
    </div>
  );
}
