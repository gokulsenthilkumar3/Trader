"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { OutlookPanel } from "@/components/OutlookPanel";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  inputClass,
  DataColumn,
  DataTable,
  EmptyState,
  Panel,
  SearchInput,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  Tooltip,
  useCountUp,
  useToast,
} from "@/components/ui";
import { WorldChoropleth } from "@/components/WorldChoropleth";
import { api } from "@/lib/api";
import { formatMoney, formatPct, formatProvenance } from "@/lib/format";
import type { MarketOpportunityResult, ScoringWeights } from "@/lib/types";
import {
  CheckCircle2,
  Compass,
  ExternalLink,
  Gift,
  Info,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";

const DEFAULT_WEIGHTS: ScoringWeights = {
  demand: 20,
  growth: 12,
  volume: 12,
  price: 14,
  tariff: 14,
  competition: 10,
  logistics: 10,
  risk: 8,
};

const WEIGHT_LABELS: { key: keyof ScoringWeights; label: string }[] = [
  { key: "demand", label: "Import demand $" },
  { key: "growth", label: "YoY growth %" },
  { key: "volume", label: "Physical volume" },
  { key: "price", label: "Price spread" },
  { key: "tariff", label: "FTA & duty" },
  { key: "competition", label: "Low competition" },
  { key: "logistics", label: "Freight efficiency" },
  { key: "risk", label: "Low entry risk" },
];

const HEATMAP_SCALES: Record<string, { label: string; colors: string[] }> = {
  teal_amber: { label: "Teal → Amber", colors: ["#E8E1D6", "#99D5CD", "#0F766E", "#E8A33D"] },
  emerald_coral: { label: "Emerald → Coral", colors: ["#D9F0EC", "#3FB883", "#E8A33D", "#D6564A"] },
  indigo_gold: { label: "Indigo → Gold", colors: ["#E2E8F0", "#64748B", "#375A9E", "#F0B14D"] },
};

function MiniSparkline({ values, stroke = "#0F766E" }: { values: number[]; stroke?: string }) {
  const pts = useMemo(() => {
    const arr = values.length >= 2 ? values : [values[0] ?? 1, values[0] ?? 1];
    const minV = Math.min(...arr);
    const maxV = Math.max(...arr);
    const span = maxV - minV || 1;
    return arr
      .map((v, i) => `${((i / Math.max(1, arr.length - 1)) * 78).toFixed(1)},${(22 - ((v - minV) / span) * 18).toFixed(1)}`)
      .join(" ");
  }, [values]);

  return (
    <svg viewBox="0 0 78 24" className="h-6 w-20 shrink-0" aria-label="Trend sparkline">
      <polyline fill="none" stroke={stroke} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={pts} />
    </svg>
  );
}

function HeroMarketCard({
  market,
  currency,
  fxRates,
  isPrimaryBenchmark,
  onOpenCountry,
  onSimulate,
  onSelectVerdict,
}: {
  market: MarketOpportunityResult;
  currency: string;
  fxRates: Record<string, number>;
  isPrimaryBenchmark: boolean;
  onOpenCountry: (iso2: string) => void;
  onSimulate: (iso2: string) => void;
  onSelectVerdict: (iso2: string) => void;
}) {
  const animatedScore = useCountUp(market.scores.overall_priority_score, 750);
  const animatedImports = useCountUp(market.import_value_usd, 750);

  const ringRadius = 21;
  const circumference = 2 * Math.PI * ringRadius;
  const pct = Math.max(0, Math.min(100, animatedScore));
  const strokeDashoffset = circumference - (pct / 100) * circumference;

  return (
    <div
      className={`stat-card relative overflow-hidden p-4 ${
        isPrimaryBenchmark
          ? "border-[var(--brand)]/40 bg-gradient-to-br from-[var(--surface)] via-[var(--bg)] to-[var(--brand-soft)]"
          : ""
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-2xl leading-none">{market.flag_emoji}</span>
            <button
              type="button"
              onClick={() => onOpenCountry(market.country_iso2)}
              className="truncate text-left font-serif text-[16px] font-semibold text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
            >
              {market.country_name}
            </button>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--muted)]">
            <span>{market.country_iso2}</span>
            <span>·</span>
            <span>Vol #{market.volume_rank || "—"}</span>
            {isPrimaryBenchmark && <Badge tone="blue">US Benchmark</Badge>}
            {market.high_volume_low_competition && <Badge tone="positive">High-Vol Low-Comp</Badge>}
            {market.origin_trade_status === "reported" && market.origin_share_pct != null && (
              <Badge tone="positive">Your share {market.origin_share_pct.toFixed(1)}%</Badge>
            )}
            {market.origin_trade_status === "no_reported_trade" && <Badge tone="blue">Under $100k from you</Badge>}
            {market.restriction && <Badge tone="risk">{market.restriction.level} restrictions</Badge>}
          </div>
          {market.restriction && (
            <div className="mt-1.5 text-[11px] text-[var(--bad)]">{market.restriction.summary}</div>
          )}
        </div>

        <div className="relative flex h-12 w-12 shrink-0 items-center justify-center">
          <svg className="h-12 w-12 -rotate-90" viewBox="0 0 52 52">
            <circle cx="26" cy="26" r={ringRadius} fill="none" stroke="var(--line)" strokeWidth="4" />
            <circle
              cx="26"
              cy="26"
              r={ringRadius}
              fill="none"
              stroke="var(--brand)"
              strokeWidth="4"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
            />
          </svg>
          <span className="num absolute text-[12px] font-bold text-[var(--ink)]">
            {animatedScore.toFixed(0)}
          </span>
        </div>
      </div>

      <div className="mt-3 flex items-end justify-between gap-2">
        <div>
          <div className="text-[11px] text-[var(--muted)]">Annual import demand</div>
          <div className="num font-serif text-[26px] font-semibold leading-tight text-[var(--ink)]">
            {formatMoney(animatedImports, currency, fxRates, true)}
          </div>
          <div className="num text-[11px] text-[var(--muted)]">
            {market.import_quantity.toLocaleString()} {market.quantity_unit}
          </div>
        </div>
        <MiniSparkline values={market.sparkline} stroke="var(--brand)" />
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-2.5 text-[11.5px]">
        <div className="flex items-center gap-1.5">
          <span
            className={`num inline-flex items-center rounded-full px-2 py-0.5 font-semibold ${
              market.yoy_growth_pct >= 0
                ? "bg-[#2F9E6E]/12 text-[#1E7550]"
                : "bg-[#D6564A]/12 text-[#A8382E]"
            }`}
          >
            {formatPct(market.yoy_growth_pct)}
          </span>
          <span className="num text-[var(--muted)]">Duty {market.effective_duty_pct.toFixed(1)}%</span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelectVerdict(market.country_iso2)}
            className="rounded-full border border-[var(--line)] bg-[var(--surface-2)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--ink)] hover:border-[var(--brand)]"
          >
            Verdict
          </button>
          <button
            type="button"
            onClick={() => onSimulate(market.country_iso2)}
            className="rounded-full border border-[var(--brand)]/35 bg-[var(--surface)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--brand)] transition hover:bg-[var(--brand)] hover:text-white"
          >
            Simulate
          </button>
        </div>
      </div>
    </div>
  );
}

export function OpportunityTab({
  onSimulateCountry,
}: {
  onSimulateCountry: (iso2: string) => void;
}) {
  const {
    hsCode,
    originCountry,
    destCountry,
    setDestCountry,
    perspective,
    currency,
    openCountryDrawer,
  } = useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [searchText, setSearchText] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [ftaOnly, setFtaOnly] = useState(false);
  const [volumeFocus, setVolumeFocus] = useState(false);
  const [showSliders, setShowSliders] = useState(false);
  const [weights, setWeights] = useState<ScoringWeights>(DEFAULT_WEIGHTS);
  const [sortKey, setSortKey] = useState("overall_priority_score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [heatmapScale, setHeatmapScale] = useState<string>("teal_amber");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  // "Your numbers": drafts are edited freely, and only sent to the server when the user presses Apply.
  type Numbers = { cost: string; per: "kg" | "unit"; weight: string; minMarketM: string; outlier: string };
  const NUMBERS_DEFAULT: Numbers = { cost: "", per: "kg", weight: "", minMarketM: "0.25", outlier: "4" };
  const [draft, setDraft] = useState<Numbers>(NUMBERS_DEFAULT);
  const [applied, setApplied] = useState<Numbers>(NUMBERS_DEFAULT);
  const NUMBERS_KEY = "tb.opportunity.numbers";
  useEffect(() => {
    // Restore after mount (deferred: it reacts to browser storage, it is not state derived during render).
    const t = window.setTimeout(() => {
      try {
        const saved = JSON.parse(window.localStorage.getItem(NUMBERS_KEY) ?? "null") as Numbers | null;
        if (saved && typeof saved.cost === "string" && typeof saved.minMarketM === "string") {
          setDraft(saved);
          setApplied(saved);
        }
      } catch {
        /* ignore corrupt storage */
      }
    }, 0);
    return () => window.clearTimeout(t);
  }, []);
  const costNum = Number(applied.cost);
  const hasCost = applied.cost.trim() !== "" && Number.isFinite(costNum) && costNum > 0;
  const weightNum = applied.per === "kg" ? 1 : Number(applied.weight);
  const numbersPayload = {
    exporter_unit_price_usd: hasCost ? costNum : undefined,
    unit_weight_kg: hasCost && Number.isFinite(weightNum) && weightNum > 0 ? weightNum : undefined,
    min_market_import_usd: Math.max(0, Number(applied.minMarketM) || 0) * 1_000_000,
    price_outlier_factor: Math.min(100, Math.max(1.5, Number(applied.outlier) || 4)),
  };
  const draftCostNum = Number(draft.cost);
  const draftValid =
    (draft.cost.trim() === "" || (Number.isFinite(draftCostNum) && draftCostNum > 0)) &&
    (draft.cost.trim() === "" || draft.per === "kg" || (Number(draft.weight) > 0 && Number.isFinite(Number(draft.weight)))) &&
    Number(draft.minMarketM) >= 0 &&
    Number(draft.outlier) >= 1.5;

  const filterKey = `${hsCode}|${originCountry}|${perspective}|${ftaOnly}|${debouncedSearch}|${volumeFocus}|${JSON.stringify(weights)}`;
  const [pageState, setPageState] = useState({ key: "", page: 1 });
  const page = pageState.key === filterKey ? pageState.page : 1;
  const setPage = (next: number) => setPageState({ key: filterKey, page: next });

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(searchText), 220);
    return () => clearTimeout(t);
  }, [searchText]);

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });

  const perspectiveQuery = useQuery({
    queryKey: ["perspective-brief", perspective, hsCode, originCountry, destCountry],
    queryFn: () =>
      api.getPerspectiveBrief(perspective, {
        hs_code: hsCode,
        origin: originCountry,
        destination: destCountry,
      }),
  });

  const tableQuery = useQuery({
    queryKey: [
      "opportunities",
      originCountry,
      hsCode,
      perspective,
      debouncedSearch,
      ftaOnly,
      volumeFocus,
      weights,
      sortKey,
      sortDir,
      page,
      applied,
    ],
    queryFn: () =>
      api.searchOpportunities({
        ...numbersPayload,
        origin_country: originCountry,
        hs_code: hsCode,
        quantity: 1000,
        search: debouncedSearch || undefined,
        fta_only: ftaOnly,
        apply_preferential_fta: true,
        perspective,
        sort_by: sortKey,
        sort_dir: sortDir,
        page,
        pageSize: 8,
        weights: showSliders ? weights : undefined,
        volume_focus: volumeFocus,
      }),
    refetchInterval: (q) => (q.state.data?.summary?.origin_data_state === "loading" ? 6000 : false),
  });

  const allMarketsQuery = useQuery({
    queryKey: ["opportunities-all", originCountry, hsCode, perspective, volumeFocus, applied],
    queryFn: () =>
      api.searchOpportunities({
        ...numbersPayload,
        origin_country: originCountry,
        hs_code: hsCode,
        quantity: 1000,
        apply_preferential_fta: true,
        perspective,
        sort_by: volumeFocus ? "import_quantity" : "overall_priority_score",
        sort_dir: "desc",
        page: 1,
        pageSize: 60,
        volume_focus: volumeFocus,
      }),
  });

  const verdictQuery = useQuery({
    queryKey: ["country-verdict", hsCode, originCountry, destCountry, perspective],
    queryFn: () =>
      api.getCountryVerdict({
        hs_code: hsCode,
        origin: originCountry,
        destination: destCountry,
        perspective,
      }),
  });

  const reportPreviewQuery = useQuery({
    queryKey: ["opp-report-charts", hsCode, originCountry, currency],
    queryFn: () =>
      api.getReport("overview", {
        hs: hsCode,
        origin: originCountry,
        from: "2021",
        to: "2025",
        currency,
      }),
  });

  const ingestMutation = useMutation({
    mutationFn: () =>
      api.triggerOnDemandIngestion({
        hs_code: hsCode,
        origin: originCountry,
        destination: destCountry,
        force_refresh: true,
      }),
    onSuccess: (res) => {
      toast({
        title: `Live UN Comtrade & Tariffs Updated (HS ${res.hs_code})`,
        description: `${res.records_ingested} new trade flows, ${res.tariffs_refreshed} tariff updates.`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunities-all"] });
      void queryClient.invalidateQueries({ queryKey: ["country-verdict"] });
      void queryClient.invalidateQueries({ queryKey: ["perspective-brief"] });
    },
    onError: (e: Error) => {
      toast({ title: "Live ingestion error", description: e.message, tone: "error" });
    },
  });

  const fxRates = fxQuery.data?.rates ?? { USD: 1 };
  const summary = tableQuery.data?.summary;
  const animatedImportPool = useCountUp(summary?.total_import_pool_usd ?? 0, 750);
  const animatedBestMargin = useCountUp(summary?.best_margin_pct ?? 0, 750);
  const animatedTopScore = useCountUp(summary?.top_score ?? 0, 750);

  const countryOptions = useMemo<SelectOption[]>(() => {
    return (countriesQuery.data?.items ?? []).map((c) => ({
      value: c.iso2,
      label: c.name,
      group: c.region,
      prefix: c.flag_emoji,
      sublabel: c.iso2,
    }));
  }, [countriesQuery.data]);

  const heroMarkets = useMemo(() => {
    const pool = allMarketsQuery.data?.items ?? [];
    if (pool.length === 0) return [];
    const usCard = pool.find((m) => m.country_iso2 === "US");
    const others = pool.filter((m) => m.country_iso2 !== "US");
    return usCard ? [usCard, ...others.slice(0, 3)] : others.slice(0, 4);
  }, [allMarketsQuery.data?.items]);

  // Radar Chart Option
  const radarOption = useMemo(() => {
    const radar = reportPreviewQuery.data?.radar_scoring;
    if (!radar || radar.series.length === 0) return {};
    const colors = ["#0F766E", "#E8A33D", "#375A9E", "#2F9E6E"];
    return {
      tooltip: { trigger: "item" },
      legend: { bottom: 0, textStyle: { color: "#64748B", fontSize: 11 } },
      radar: {
        indicator: radar.indicators,
        radius: "62%",
        center: ["50%", "45%"],
      },
      series: [
        {
          type: "radar",
          data: radar.series.map((s, idx) => ({
            name: `${s.iso2} ${s.country}`,
            value: s.values,
            lineStyle: { color: colors[idx % colors.length], width: 2 },
            itemStyle: { color: colors[idx % colors.length] },
            areaStyle: { color: colors[idx % colors.length], opacity: 0.12 },
          })),
        },
      ],
    };
  }, [reportPreviewQuery.data?.radar_scoring]);

  // Product x Country Heatmap Option
  const prodCountryHeatmapOption = useMemo(() => {
    const rows = reportPreviewQuery.data?.product_country_heatmap ?? [];
    const xCountries = Array.from(new Set(rows.map((r) => `${r.iso2}`)));
    const yProducts = Array.from(new Set(rows.map((r) => `${r.hs_code} ${r.hs_title}`)));
    const data = rows.map((r) => ({
      value: [xCountries.indexOf(r.iso2), yProducts.indexOf(`${r.hs_code} ${r.hs_title}`), r.import_value_m],
      iso2: r.iso2,
    }));
    const maxV = Math.max(20, ...rows.map((r) => r.import_value_m));
    const palette = HEATMAP_SCALES[heatmapScale]?.colors ?? HEATMAP_SCALES.teal_amber.colors;

    return {
      tooltip: {
        formatter: (p: { value: [number, number, number] }) =>
          `${yProducts[p.value[1]]}<br/>${xCountries[p.value[0]]}: <b>${p.value[2]}M ${currency}</b>`,
      },
      grid: { left: 195, right: 24, top: 18, bottom: 52 },
      xAxis: { type: "category", data: xCountries, splitArea: { show: true } },
      yAxis: { type: "category", data: yProducts, splitArea: { show: true } },
      visualMap: {
        min: 0,
        max: maxV,
        orient: "horizontal",
        left: "center",
        bottom: 4,
        inRange: { color: palette },
      },
      series: [
        {
          type: "heatmap",
          data,
          label: { show: true, fontSize: 10.5, formatter: (p: { value: [number, number, number] }) => `${p.value[2]}M` },
        },
      ],
    };
  }, [reportPreviewQuery.data?.product_country_heatmap, currency, heatmapScale]);

  const toggleSort = (key: string) => {
    if (sortKey === key) setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    else {
      setSortKey(key);
      setSortDir("desc");
    }
    setPage(1);
  };

  const toggleCompare = (iso2: string) => {
    setCompareIds((prev) =>
      prev.includes(iso2) ? prev.filter((x) => x !== iso2) : prev.length < 3 ? [...prev, iso2] : prev
    );
  };

  const columns: DataColumn<MarketOpportunityResult>[] = [
    {
      key: "select",
      header: "Compare",
      hideable: false,
      render: (m) => (
        <input
          type="checkbox"
          checked={compareIds.includes(m.country_iso2)}
          onChange={() => toggleCompare(m.country_iso2)}
          aria-label={`Compare ${m.country_name}`}
          className="h-4 w-4 accent-[var(--brand)]"
        />
      ),
    },
    {
      key: "country",
      header: "Destination country",
      render: (m) => (
        <div className="flex items-center gap-2.5">
          <span className="text-lg">{m.flag_emoji}</span>
          <div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => openCountryDrawer(m.country_iso2)}
                className="font-semibold text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
              >
                {m.country_name}
              </button>
              <Link
                href={`/countries/${m.country_iso2}`}
                aria-label={`Open full profile for ${m.country_name}`}
                className="text-[var(--muted)] hover:text-[var(--brand)]"
              >
                <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
            <div className="flex flex-wrap items-center gap-1 text-[11px] text-[var(--muted)]">
              <span>{m.region}</span>
              {m.high_volume_low_competition && <Badge tone="positive">High-Vol Low-Comp</Badge>}
            </div>
          </div>
        </div>
      ),
      exportValue: (m) => `${m.country_name} (${m.country_iso2})`,
    },
    {
      key: "import_value_usd",
      header: "Import value",
      align: "right",
      sortable: true,
      render: (m) => (
        <div className="num">
          <div className="font-semibold text-[var(--ink)]">
            {formatMoney(m.import_value_usd, currency, fxRates, true)}
          </div>
          <div className="text-[11px] text-[var(--muted)]">
            Unit {formatMoney(m.benchmark_unit_value_usd, currency, fxRates)}
          </div>
        </div>
      ),
      exportValue: (m) => m.import_value_usd,
    },
    {
      key: "import_quantity",
      header: "Quantity / Volume",
      align: "right",
      sortable: true,
      render: (m) => (
        <div className="num">
          <div className="font-medium text-[var(--ink)]">
            {m.import_quantity.toLocaleString()} {m.quantity_unit}
          </div>
          <div className="text-[11px] text-[var(--muted)]">Vol rank #{m.volume_rank}</div>
        </div>
      ),
      exportValue: (m) => m.import_quantity,
    },
    {
      key: "trend",
      header: "Trend",
      render: (m) => <MiniSparkline values={m.sparkline} stroke="var(--brand)" />,
    },
    {
      key: "yoy_growth_pct",
      header: "YoY %",
      align: "right",
      sortable: true,
      render: (m) => (
        <span
          className={`num inline-flex items-center rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${
            m.yoy_growth_pct >= 0
              ? "bg-[#2F9E6E]/12 text-[#1E7550]"
              : "bg-[#D6564A]/12 text-[#A8382E]"
          }`}
        >
          {formatPct(m.yoy_growth_pct)}
        </span>
      ),
      exportValue: (m) => m.yoy_growth_pct,
    },
    {
      key: "effective_duty_pct",
      header: "Eff. duty",
      align: "right",
      sortable: true,
      render: (m) => (
        <div className="num">
          <span className="font-medium text-[var(--ink)]">{m.effective_duty_pct.toFixed(1)}%</span>
          {m.mfn_duty_pct !== m.effective_duty_pct && (
            <div className="text-[11px] text-[var(--muted)] line-through">{m.mfn_duty_pct.toFixed(1)}%</div>
          )}
        </div>
      ),
      exportValue: (m) => m.effective_duty_pct,
    },
    {
      key: "margin_pct",
      header: "Margin",
      align: "right",
      sortable: true,
      render: (m) => (
        <span
          className={`num inline-flex items-center rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${
            m.scores.margin_pct >= 0
              ? "bg-[#2F9E6E]/12 text-[#1E7550]"
              : "bg-[#D6564A]/12 text-[#A8382E]"
          }`}
        >
          {formatPct(m.scores.margin_pct)}
        </span>
      ),
      exportValue: (m) => m.scores.margin_pct,
    },
    {
      key: "overall_priority_score",
      header: "Weighted score",
      sortable: true,
      render: (m) => (
        <div className="flex items-center gap-2">
          <div className="h-2 w-20 overflow-hidden rounded-full bg-[var(--surface-2)]">
            <div
              className="score-fill h-full rounded-full bg-[var(--brand)]"
              style={{ width: `${Math.min(100, Math.max(0, m.scores.overall_priority_score))}%` }}
            />
          </div>
          <span className="num text-[12.5px] font-bold text-[var(--ink)]">
            {m.scores.overall_priority_score.toFixed(1)}
          </span>
        </div>
      ),
      exportValue: (m) => m.scores.overall_priority_score,
    },
    {
      key: "verdict",
      header: "Verdict & provenance",
      render: (m) => (
        <div className="flex items-center gap-1.5">
          {m.verdict && (
            <Badge
              tone={
                m.verdict.verdict === "Strong"
                  ? "positive"
                  : m.verdict.verdict === "Watch"
                  ? "warning"
                  : "risk"
              }
            >
              {m.verdict.verdict}
            </Badge>
          )}
          <Tooltip
            content={
              <div className="space-y-0.5">
                <div className="font-semibold">Data provenance</div>
                <div>
                  {m.source_label ||
                    formatProvenance(
                      m.source_label,
                      m.source,
                      m.data_status,
                      m.source_updated_at
                    )}
                </div>
              </div>
            }
          >
            <Info className="h-3.5 w-3.5 text-[var(--muted)] hover:text-[var(--ink)]" />
          </Tooltip>
        </div>
      ),
      exportValue: (m) => m.verdict?.verdict ?? "Watch",
    },
    {
      key: "actions",
      header: "Action",
      align: "right",
      hideable: false,
      render: (m) => (
        <div className="flex justify-end gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setDestCountry(m.country_iso2);
              onSimulateCountry(m.country_iso2);
            }}
          >
            Simulate
          </Button>
        </div>
      ),
    },
  ];

  const rows = useMemo(() => tableQuery.data?.items ?? [], [tableQuery.data?.items]);
  const comparedMarkets = useMemo(() => {
    const pool = allMarketsQuery.data?.items ?? rows;
    return compareIds
      .map((id) => pool.find((m) => m.country_iso2 === id))
      .filter((x): x is MarketOpportunityResult => Boolean(x));
  }, [compareIds, allMarketsQuery.data?.items, rows]);

  const brief = perspectiveQuery.data;
  const activeVerdict = verdictQuery.data?.verdict;

  return (
    <div className="space-y-6">
      {/* Perspective Command Banner + Freshness Action */}
      <div className="rounded-[14px] border border-[var(--line)] bg-gradient-to-r from-[var(--surface)] via-[var(--surface)] to-[var(--brand-soft)]/50 p-5 shadow-[var(--shadow)]">
        <div className="grid grid-cols-1 items-center gap-4 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue">{perspective.replace(/_/g, " ")} perspective</Badge>
              <Badge tone="neutral">HS {hsCode}</Badge>
              <Badge tone="neutral">Origin: {originCountry}</Badge>
              {summary?.period && <Badge tone="positive">Comtrade {summary.period}</Badge>}
            </div>
            <h2 className="mt-2 font-serif text-[22px] font-semibold text-[var(--ink)]">
              {brief?.headline ?? "Global Export Opportunity Intelligence"}
            </h2>
            <p className="mt-1 text-[13px] text-[var(--muted)]">
              {brief?.product_description || brief?.subheadline}
            </p>
            {brief?.demand_summary && (
              <p className="mt-1 text-[12.5px] font-medium text-[var(--brand)]">{brief.demand_summary}</p>
            )}
          </div>

          <div className="lg:col-span-4 flex flex-col items-start gap-2 lg:items-end">
            <Button
              variant="primary"
              loading={ingestMutation.isPending}
              onClick={() => ingestMutation.mutate()}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh live UN Comtrade & Tariffs
            </Button>
            <div className="text-[11.5px] text-[var(--muted)]">
              Pulls real trade flows & WDI tariffs into local DB cache
            </div>
          </div>
        </div>
      </div>

      {/* KPI 12-Col Hero Grid with 40-56px Display Figures */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="stat-card p-5">
          <div className="text-[12px] font-medium text-[var(--muted)]">Global import pool</div>
          <div className="hero-metric mt-1.5 font-semibold text-[var(--ink)]">
            {formatMoney(animatedImportPool, currency, fxRates, true)}
          </div>
          <div className="mt-1.5 text-[12px] text-[var(--muted)]">
            {(summary?.total_import_quantity ?? 0).toLocaleString()} physical units ·{" "}
            {summary?.high_vol_low_comp_count ?? 0} high-vol low-comp
          </div>
        </div>

        <div className="stat-card p-5">
          <div className="text-[12px] font-medium text-[var(--muted)]">Top destination</div>
          <div className="mt-1.5 flex items-center gap-2">
            {summary?.top_country_flag && <span className="text-3xl">{summary.top_country_flag}</span>}
            <span className="font-serif text-[26px] font-semibold text-[var(--ink)]">
              {tableQuery.isLoading ? "Loading…" : summary?.top_country ?? "None"}
            </span>
          </div>
          <div className="mt-2 text-[12px] text-[var(--muted)]">
            Weighted score{" "}
            <span className="num font-bold text-[var(--brand)]">{animatedTopScore.toFixed(1)}</span> / 100
          </div>
        </div>

        <div className="stat-card p-5">
          <div className="text-[12px] font-medium text-[var(--muted)]">Best modeled margin</div>
          {summary?.best_margin_pct == null ? (
            <div className="hero-metric mt-1.5 font-semibold text-[var(--muted)]">—</div>
          ) : (
            <div className="hero-metric mt-1.5 font-semibold text-[var(--good)]">
              {animatedBestMargin.toFixed(1)}%
            </div>
          )}
          <div className="mt-1.5 text-[12px] text-[var(--muted)]">
            {summary?.best_margin_pct == null
              ? "Enter your unit cost to see margin"
              : `After freight, duty & CBAM (${perspective.replace(/_/g, " ")})`}
          </div>
          {summary?.origin_data_note && (
            <div className="mt-2 text-[11px] text-[var(--brand)]">{summary.origin_data_note}</div>
          )}
          {summary?.origin_restriction && (
            <div className="mt-2 rounded-lg border border-red-300/60 bg-red-50 p-2 text-[11px] text-red-900">
              Your origin country is under {summary.origin_restriction.level} restrictions: {summary.origin_restriction.summary}
            </div>
          )}
          {!!summary?.excluded_restricted_countries?.length && (
            <div className="mt-2 text-[11px] text-[var(--muted)]">
              Hidden (embargoed, not tradable): {summary.excluded_restricted_countries.join(", ")}.
            </div>
          )}
          {summary?.benchmark_note && (
            <div className="mt-2 text-[11px] text-[var(--muted)]">{summary.benchmark_note}</div>
          )}
          {summary?.cost_warning && (
            <div className="mt-2 rounded-lg border border-amber-300/60 bg-amber-50 p-2 text-[11px] text-amber-900">
              {summary.cost_warning}
            </div>
          )}
        </div>

        <div className="stat-card p-5">
          <div className="text-[12px] font-medium text-[var(--muted)]">FTA &amp; scheme pathways</div>
          <div className="hero-metric mt-1.5 font-semibold text-[var(--brand)]">
            {summary?.active_fta_count ?? 0}
            <span className="ml-1.5 text-[16px] font-normal text-[var(--muted)]">FTAs active</span>
          </div>
          <div className="mt-1.5 text-[12px] text-[var(--muted)]">
            {(brief?.schemes_and_incentives.length ?? 0) + (brief?.grants_and_sponsorships.length ?? 0)} grants/schemes
          </div>
        </div>
      </div>

      {/* Featured US & Top Destination Cards */}
      {heroMarkets.length > 0 && (
        <div>
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#E8A33D]" />
              <h2 className="font-serif text-[18px] font-semibold text-[var(--ink)]">
                Priority destination cards
              </h2>
            </div>
            <Link
              href={`/reports?hs=${encodeURIComponent(hsCode)}&origin=${encodeURIComponent(originCountry)}&currency=${encodeURIComponent(currency)}`}
              className="text-[12.5px] font-semibold text-[var(--brand)] hover:underline"
            >
              Open drag-resize Reports Suite →
            </Link>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            {heroMarkets.map((m) => (
              <HeroMarketCard
                key={m.country_iso2}
                market={m}
                currency={currency}
                fxRates={fxRates}
                isPrimaryBenchmark={m.country_iso2 === "US"}
                onOpenCountry={openCountryDrawer}
                onSimulate={(iso) => {
                  setDestCountry(iso);
                  onSimulateCountry(iso);
                }}
                onSelectVerdict={(iso) => setDestCountry(iso)}
              />
            ))}
          </div>
        </div>
      )}

      <OutlookPanel hsCode={hsCode} destination={destCountry} currency={currency} />

      {/* Sell-to-Any-Country Verdict & Next-Best-Actions */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <Panel
            title="Sell-to-country Opportunity Verdict"
            subtitle={`Actionable playbook for HS ${hsCode} from ${originCountry} into any destination`}
            actions={
              <div className="w-[220px]">
                <SelectCombobox
                  ariaLabel="Destination country for verdict"
                  variant="pill"
                  options={countryOptions}
                  value={destCountry}
                  onChange={setDestCountry}
                  placeholder="Pick destination…"
                />
              </div>
            }
          >
            {verdictQuery.isLoading ? (
              <SkeletonRows rows={3} />
            ) : activeVerdict ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      tone={
                        activeVerdict.verdict === "Strong"
                          ? "positive"
                          : activeVerdict.verdict === "Watch"
                          ? "warning"
                          : "risk"
                      }
                    >
                      {activeVerdict.verdict === "Strong" ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5" />
                      )}
                      Verdict: {activeVerdict.verdict}
                    </Badge>
                    <Badge tone="blue">Best Incoterm: {activeVerdict.best_incoterm}</Badge>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => openCountryDrawer(destCountry)}
                  >
                    Open {destCountry} profile
                  </Button>
                </div>

                <h3 className="font-serif text-[18px] font-semibold text-[var(--ink)]">
                  {activeVerdict.headline}
                </h3>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                    <div className="text-[12px] font-semibold text-[var(--ink)]">Key drivers</div>
                    <ul className="mt-1.5 space-y-1 text-[12px] text-[var(--muted)]">
                      {activeVerdict.reasons.map((r, i) => (
                        <li key={i}>• {r}</li>
                      ))}
                    </ul>
                    <div className="mt-3 text-[12px] font-semibold text-[var(--ink)]">
                      Required documents &amp; buyer segments
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {activeVerdict.required_documents.map((doc) => (
                        <Badge key={doc} tone="neutral">
                          {doc}
                        </Badge>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                    <div className="text-[12px] font-semibold text-[var(--ink)]">
                      Step-by-step guide to start selling
                    </div>
                    <ol className="mt-1.5 space-y-1.5 text-[12px] text-[var(--ink)]">
                      {activeVerdict.step_by_step_guide.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  </div>
                </div>
              </div>
            ) : null}
          </Panel>
        </div>

        {/* Perspective Schemes, Grants, Sponsorships & Operational Problems */}
        <div className="lg:col-span-5">
          <Panel
            title="Schemes, grants & trade bottlenecks"
            subtitle={`Curated for ${perspective.replace(/_/g, " ")} on HS ${hsCode}`}
          >
            {perspectiveQuery.isLoading ? (
              <SkeletonRows rows={3} />
            ) : brief ? (
              <div className="space-y-3 max-h-[340px] overflow-y-auto pr-1">
                {[...brief.schemes_and_incentives, ...brief.grants_and_sponsorships].map((s) => (
                  <div
                    key={s.id}
                    className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/45 p-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="flex items-center gap-1.5 text-[13px] font-semibold text-[var(--ink)]">
                        <Gift className="h-3.5 w-3.5 shrink-0 text-[var(--good)]" />
                        {s.title}
                      </span>
                      <Badge tone="positive">{s.benefit_value}</Badge>
                    </div>
                    <p className="mt-1 text-[12px] text-[var(--muted)]">{s.summary}</p>
                  </div>
                ))}

                {brief.operational_problems.map((p) => (
                  <div
                    key={p.id}
                    className="rounded-xl border border-[#D6564A]/30 bg-[#D6564A]/8 p-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="flex items-center gap-1.5 text-[13px] font-semibold text-[#B83B30]">
                        <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                        {p.title}
                      </span>
                      <Badge tone="risk">{p.benefit_value}</Badge>
                    </div>
                    <p className="mt-1 text-[12px] text-[var(--muted)]">{p.summary}</p>
                  </div>
                ))}
              </div>
            ) : null}
          </Panel>
        </div>
      </div>

      {/* Choropleth + Radar + Product x Country Heatmap */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-7">
          {allMarketsQuery.isLoading ? (
            <Panel title="Global opportunity map">
              <SkeletonRows rows={4} />
            </Panel>
          ) : (
            <WorldChoropleth
              markets={allMarketsQuery.data?.items ?? []}
              countries={countriesQuery.data?.items ?? []}
              currency={currency}
              fxRates={fxRates}
              onSelectCountry={openCountryDrawer}
            />
          )}
        </div>

        <div className="lg:col-span-5">
          {reportPreviewQuery.isLoading ? (
            <Panel title="Market scoring radar">
              <SkeletonRows rows={4} />
            </Panel>
          ) : (
            <EChartBox
              title="Multi-factor market radar"
              subtitle="Demand, volume, growth, FTA, low competition & risk across top 4"
              option={radarOption}
              height={300}
              fileBaseName={`market-radar-${hsCode}`}
            />
          )}
        </div>
      </div>

      {reportPreviewQuery.data && reportPreviewQuery.data.product_country_heatmap.length > 0 && (
        <EChartBox
          title="Product × Country demand heatmap"
          subtitle={`Import pool (${currency} millions) — click any cell to open country drawer`}
          option={prodCountryHeatmapOption}
          height={290}
          csvRows={reportPreviewQuery.data.product_country_heatmap}
          fileBaseName={`product-country-heatmap-${hsCode}`}
          headerActions={
            <div className="flex items-center gap-1">
              {Object.entries(HEATMAP_SCALES).map(([k, cfg]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setHeatmapScale(k)}
                  className={`rounded-full border px-2 py-0.5 text-[10.5px] font-medium ${
                    heatmapScale === k
                      ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                      : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
                  }`}
                >
                  {cfg.label}
                </button>
              ))}
            </div>
          }
          onPointClick={(params) => {
            const p = params as { data?: { iso2?: string } };
            if (p?.data?.iso2) openCountryDrawer(p.data.iso2);
          }}
        />
      )}

      {/* Ranked Table with Interactive Weight Sliders & Quantity Focus */}
      <Panel
        title="Where-to-sell market ranking"
        subtitle={`HS ${hsCode} from ${originCountry} — rank by custom factor weights or physical quantity`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <SearchInput
              value={searchText}
              onChange={setSearchText}
              placeholder="Search countries…"
              storageKey="tb_opp_searches"
            />
            <button
              type="button"
              onClick={() => setVolumeFocus((v) => !v)}
              className={`rounded-full border px-3 py-1.5 text-[12px] font-medium transition ${
                volumeFocus
                  ? "border-[var(--brand)] bg-[var(--brand)] text-white"
                  : "border-[var(--line)] bg-[var(--surface)] text-[var(--ink)]"
              }`}
            >
              Volume focus (kg/units)
            </button>
            <button
              type="button"
              onClick={() => setFtaOnly((v) => !v)}
              className={`rounded-full border px-3 py-1.5 text-[12px] font-medium transition ${
                ftaOnly
                  ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                  : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
              }`}
            >
              FTA in force only
            </button>
            <Button size="sm" variant="ghost" onClick={() => setShowSliders((v) => !v)}>
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Score weights
            </Button>
          </div>
        }
      >
        <form
          className="mb-5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (draftValid) {
              setApplied(draft);
              try {
                window.localStorage.setItem(NUMBERS_KEY, JSON.stringify(draft));
              } catch {
                /* storage full or blocked: the numbers still apply for this visit */
              }
            }
          }}
        >
          <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
            <div className="text-[13px] font-semibold text-[var(--ink)]">Your numbers</div>
            <div className="text-[11px] text-[var(--muted)]">
              {hasCost
                ? `Margins use your cost of $${costNum.toLocaleString()} per ${applied.per === "kg" ? "kg" : `unit (${weightNum} kg)`}.`
                : "No cost entered: margins are hidden, or use the origin's own export price as a labelled proxy."}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
            <label className="col-span-2 space-y-1 text-[12px] sm:col-span-2">
              <span className="text-[var(--muted)]">Your cost (USD)</span>
              <div className="flex gap-2">
                <input
                  inputMode="decimal"
                  value={draft.cost}
                  placeholder="e.g. 12.50"
                  onChange={(e) => setDraft({ ...draft, cost: e.target.value })}
                  className={inputClass}
                />
                <select
                  value={draft.per}
                  onChange={(e) => setDraft({ ...draft, per: e.target.value as "kg" | "unit" })}
                  className={inputClass}
                  aria-label="Cost basis"
                >
                  <option value="kg">per kg</option>
                  <option value="unit">per unit</option>
                </select>
              </div>
            </label>
            <label className="space-y-1 text-[12px]">
              <span className="text-[var(--muted)]">Unit weight (kg)</span>
              <input
                inputMode="decimal"
                disabled={draft.per === "kg"}
                value={draft.per === "kg" ? "1" : draft.weight}
                onChange={(e) => setDraft({ ...draft, weight: e.target.value })}
                className={inputClass}
              />
            </label>
            <label className="space-y-1 text-[12px]">
              <span className="text-[var(--muted)]">Min market size (USD m)</span>
              <input
                inputMode="decimal"
                value={draft.minMarketM}
                onChange={(e) => setDraft({ ...draft, minMarketM: e.target.value })}
                className={inputClass}
              />
            </label>
            <label className="space-y-1 text-[12px]">
              <span className="text-[var(--muted)]">Price outlier ×</span>
              <input
                inputMode="decimal"
                value={draft.outlier}
                onChange={(e) => setDraft({ ...draft, outlier: e.target.value })}
                className={inputClass}
              />
            </label>
            <div className="flex items-end gap-2">
              <Button type="submit" size="sm" variant="primary" disabled={!draftValid}>
                Apply
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setDraft(NUMBERS_DEFAULT);
                  setApplied(NUMBERS_DEFAULT);
                  try {
                    window.localStorage.removeItem(NUMBERS_KEY);
                  } catch {
                    /* ignore */
                  }
                }}
              >
                Reset
              </Button>
            </div>
          </div>
        </form>
        {showSliders && (
          <div className="mb-5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="text-[13px] font-semibold text-[var(--ink)]">
                Customize scoring weights (updates ranking live)
              </div>
              <Button size="sm" variant="secondary" onClick={() => setWeights(DEFAULT_WEIGHTS)}>
                <RotateCcw className="h-3 w-3" />
                Reset weights
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {WEIGHT_LABELS.map((w) => (
                <label key={w.key} className="space-y-1 text-[12px]">
                  <div className="flex justify-between">
                    <span className="text-[var(--muted)]">{w.label}</span>
                    <span className="num font-semibold text-[var(--brand)]">{weights[w.key]}</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={40}
                    value={weights[w.key]}
                    onChange={(e) =>
                      setWeights((prev) => ({ ...prev, [w.key]: Number(e.target.value) }))
                    }
                    className="w-full accent-[var(--brand)]"
                  />
                </label>
              ))}
            </div>
          </div>
        )}

        {tableQuery.isError && (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
            <span>Failed to load rankings: {(tableQuery.error as Error).message}</span>
            <Button size="sm" onClick={() => void tableQuery.refetch()}>
              Retry
            </Button>
          </div>
        )}

        {tableQuery.isLoading ? (
          <SkeletonRows rows={6} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<Compass className="h-8 w-8" />}
            title="No trade observations loaded yet for this HS code"
            description="Click below to pull live UN Comtrade & World Bank tariff data for this HS code right now."
            action={
              <Button variant="primary" loading={ingestMutation.isPending} onClick={() => ingestMutation.mutate()}>
                <RefreshCw className="h-3.5 w-3.5" />
                Fetch live UN Comtrade data
              </Button>
            }
          />
        ) : (
          <DataTable
            data={rows}
            columns={columns}
            rowKey={(m) => m.country_iso2}
            sortBy={sortKey}
            sortDir={sortDir}
            onSort={toggleSort}
            page={tableQuery.data?.page ?? page}
            totalPages={tableQuery.data?.totalPages ?? 1}
            totalCount={tableQuery.data?.total ?? 0}
            onPageChange={setPage}
            exportTitle={`TradeBridge Opportunities HS ${hsCode}`}
          />
        )}
      </Panel>

      {/* Slide-up Compare Drawer */}
      {comparedMarkets.length > 0 && (
        <div className="slide-up-panel sticky bottom-4 z-30 rounded-[14px] border border-[var(--brand)]/40 bg-[var(--surface)] p-4 shadow-2xl">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-serif text-[15px] font-semibold text-[var(--ink)]">
              Comparing {comparedMarkets.length} markets (max 3)
            </h3>
            <button
              type="button"
              onClick={() => setCompareIds([])}
              className="inline-flex items-center gap-1 text-[12px] text-[var(--muted)] hover:text-[var(--ink)]"
            >
              <X className="h-3.5 w-3.5" />
              Clear comparison
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {comparedMarkets.map((cm) => (
              <div key={cm.country_iso2} className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[var(--ink)]">
                    {cm.flag_emoji} {cm.country_name}
                  </span>
                  <span className="num font-semibold text-[var(--brand)]">
                    {cm.scores.overall_priority_score.toFixed(1)}
                  </span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-1.5 text-[12px]">
                  <span className="text-[var(--muted)]">Landed unit:</span>
                  <span className="num text-right font-medium text-[var(--ink)]">
                    {formatMoney(cm.scores.estimated_landed_unit_cost_usd, currency, fxRates)}
                  </span>
                  <span className="text-[var(--muted)]">Volume:</span>
                  <span className="num text-right font-medium text-[var(--ink)]">
                    {cm.import_quantity.toLocaleString()} {cm.quantity_unit}
                  </span>
                  <span className="text-[var(--muted)]">Margin:</span>
                  <span className="num text-right font-medium text-[var(--good)]">
                    {cm.scores.margin_pct.toFixed(1)}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
