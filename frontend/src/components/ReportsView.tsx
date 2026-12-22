"use client";

import React, { useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  EmptyState,
  InputField,
  Modal,
  Panel,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  Tabs,
  inputClass,
  useToast,
} from "@/components/ui";
import { api } from "@/lib/api";
import {
  ArrowDown,
  ArrowUp,
  LayoutGrid,
  Save,
  Share2,
  Trash2,
} from "lucide-react";

type WidgetItem = { id: string; title: string; w: 4 | 6 | 8 | 12 };

const ALL_WIDGETS: WidgetItem[] = [
  { id: "demand_trend", title: "Demand trend line", w: 6 },
  { id: "import_pool", title: "Import pool by region", w: 6 },
  { id: "product_heatmap", title: "Product × Country demand heatmap", w: 8 },
  { id: "treemap_chapters", title: "Top HS chapters treemap", w: 4 },
  { id: "sankey_routes", title: "Global trade routes Sankey", w: 6 },
  { id: "radar_scoring", title: "Multi-factor scoring radar", w: 6 },
  { id: "yoy_country_heatmap", title: "YoY growth heatmap (Country × Year)", w: 6 },
  { id: "yoy_region_heatmap", title: "YoY growth heatmap (Region × Year)", w: 6 },
  { id: "tariff_heatmap", title: "Tariff rates by country heatmap", w: 6 },
  { id: "margin_heatmap", title: "Margin by Incoterm heatmap", w: 6 },
  { id: "seasonality_heatmap", title: "Seasonality (Quarter × Country)", w: 6 },
  { id: "competitor_donut", title: "Competitor export share", w: 6 },
  { id: "unit_scatter", title: "Unit price vs volume scatter", w: 6 },
  { id: "duty_bubble", title: "Duty vs margin bubble", w: 6 },
  { id: "fta_region", title: "FTA coverage by region", w: 6 },
  { id: "landed_stacked", title: "Landed-cost composition", w: 12 },
  { id: "marketplace_cat", title: "Marketplace by category", w: 4 },
  { id: "order_funnel", title: "Order status funnel", w: 4 },
  { id: "orders_time", title: "Orders over time", w: 4 },
];

const TAB_WIDGETS: Record<string, string[]> = {
  overview: ["demand_trend", "import_pool", "product_heatmap", "treemap_chapters", "sankey_routes", "radar_scoring"],
  markets: ["product_heatmap", "yoy_country_heatmap", "yoy_region_heatmap", "seasonality_heatmap", "demand_trend", "import_pool"],
  competitors: ["competitor_donut", "unit_scatter", "radar_scoring", "yoy_country_heatmap"],
  tariffs: ["tariff_heatmap", "fta_region", "duty_bubble"],
  landed_cost: ["landed_stacked", "margin_heatmap", "duty_bubble"],
  marketplace: ["marketplace_cat", "sankey_routes", "fta_region"],
  orders: ["order_funnel", "orders_time", "margin_heatmap"],
};

const COLOR_SCALES: Record<string, { label: string; range: string[] }> = {
  teal_amber: { label: "Teal → Amber", range: ["#E8E1D6", "#99D5CD", "#0F766E", "#E8A33D"] },
  emerald_coral: { label: "Diverging Emerald / Coral", range: ["#D6564A", "#F3EEE6", "#2F9E6E"] },
  indigo_gold: { label: "Indigo → Gold", range: ["#E2E8F0", "#64748B", "#375A9E", "#F0B14D"] },
};

export function ReportsView() {
  const { hsCode, originCountry, currency, setCurrency, openCountryDrawer, isAuthenticated } = useWorkspace();
  const searchParams = useSearchParams();
  const shareParam = searchParams.get("share") || "";
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [subTab, setSubTab] = useState("overview");
  const [destFilter, setDestFilter] = useState("");
  const [fromYear, setFromYear] = useState("2021");
  const [toYear, setToYear] = useState("2025");
  const [colorScale, setColorScale] = useState("teal_amber");
  const [customWidgets, setCustomWidgets] = useState<WidgetItem[] | null>(null);
  const [layoutEditing, setLayoutEditing] = useState(false);
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [dashboardName, setDashboardName] = useState("");
  const [dashboardDesc, setDashboardDesc] = useState("");
  const [dragIdx, setDragIdx] = useState<number | null>(null);

  const metadataQuery = useQuery({
    queryKey: ["reference-metadata"],
    queryFn: () => api.getReferenceMetadata(),
  });
  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });
  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const savedQuery = useQuery({ queryKey: ["saved-reports"], queryFn: api.getSavedReports, enabled: isAuthenticated });
  const sharedQuery = useQuery({
    queryKey: ["shared-report", shareParam],
    queryFn: () => api.getSharedReport(shareParam),
    enabled: Boolean(shareParam),
  });

  const reportQuery = useQuery({
    queryKey: ["reports", subTab, hsCode, originCountry, destFilter, fromYear, toYear, currency],
    queryFn: () =>
      api.getReport(subTab, {
        hs: hsCode,
        origin: originCountry,
        destination: destFilter || undefined,
        from: fromYear,
        to: toYear,
        currency,
      }),
  });

  const saveMutation = useMutation({
    mutationFn: api.createSavedReport,
    onSuccess: (res) => {
      setSaveModalOpen(false);
      setDashboardName("");
      setDashboardDesc("");
      const shareUrl = `${window.location.origin}/reports?share=${res.share_token}`;
      toast({
        title: `Saved "${res.name}"`,
        description: `Shareable URL ready: ${shareUrl}`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["saved-reports"] });
    },
    onError: (e: Error) => toast({ title: "Save error", description: e.message, tone: "error" }),
  });

  const deleteSavedMutation = useMutation({
    mutationFn: api.deleteSavedReport,
    onSuccess: () => {
      toast({ title: "Saved dashboard deleted", tone: "info" });
      void queryClient.invalidateQueries({ queryKey: ["saved-reports"] });
    },
  });

  const currencyOptions = useMemo<SelectOption[]>(
    () => Object.keys(fxQuery.data?.rates ?? {}).map((c) => ({ value: c, label: c })),
    [fxQuery.data?.rates]
  );

  const countryOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All destinations", group: "Scope" },
      ...(countriesQuery.data?.items ?? []).map((c) => ({
        value: c.iso2,
        label: c.name,
        group: c.region,
        prefix: c.flag_emoji,
        sublabel: c.iso2,
      })),
    ],
    [countriesQuery.data]
  );

  const yearOptions = useMemo<SelectOption[]>(
    () => ["2021", "2022", "2023", "2024", "2025", "2026"].map((y) => ({ value: y, label: y })),
    []
  );

  const reportTabs = metadataQuery.data?.report_tabs ?? [];
  const data = reportQuery.data;

  const activeWidgets = useMemo<WidgetItem[]>(() => {
    if (customWidgets) return customWidgets;
    if (sharedQuery.data?.config_json?.widgets) {
      return sharedQuery.data.config_json.widgets.map((w) => ({
        id: w.id,
        title: w.title,
        w: ([4, 6, 8, 12].includes(w.w) ? w.w : 6) as 4 | 6 | 8 | 12,
      }));
    }
    const ids = TAB_WIDGETS[subTab] ?? TAB_WIDGETS.overview;
    return ids
      .map((id) => ALL_WIDGETS.find((w) => w.id === id))
      .filter((x): x is WidgetItem => Boolean(x));
  }, [customWidgets, sharedQuery.data, subTab]);

  const cycleWidgetWidth = (idx: number) => {
    const widths: (4 | 6 | 8 | 12)[] = [4, 6, 8, 12];
    const next = [...activeWidgets];
    const cur = next[idx];
    const nextW = widths[(widths.indexOf(cur.w) + 1) % widths.length];
    next[idx] = { ...cur, w: nextW };
    setCustomWidgets(next);
  };

  const moveWidget = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= activeWidgets.length) return;
    const next = [...activeWidgets];
    const [item] = next.splice(idx, 1);
    next.splice(target, 0, item);
    setCustomWidgets(next);
  };

  const handleDropReorder = (dropIdx: number) => {
    if (dragIdx === null || dragIdx === dropIdx) return;
    const next = [...activeWidgets];
    const [item] = next.splice(dragIdx, 1);
    next.splice(dropIdx, 0, item);
    setCustomWidgets(next);
    setDragIdx(null);
  };

  const palette = COLOR_SCALES[colorScale]?.range ?? COLOR_SCALES.teal_amber.range;

  const handlePointCountryClick = (params: unknown) => {
    const p = params as { data?: { iso2?: string } };
    if (p?.data?.iso2) openCountryDrawer(p.data.iso2);
  };

  const renderWidget = (w: WidgetItem) => {
    if (!data) return null;

    const widgetDataLength: Record<string, number> = {
      demand_trend: data.demand_trend_line.length,
      import_pool: data.import_pool_area.length,
      product_heatmap: data.product_country_heatmap.length,
      treemap_chapters: data.treemap_chapters.length,
      sankey_routes: data.sankey_routes.links.length,
      radar_scoring: data.radar_scoring.series.length,
      yoy_country_heatmap: data.yoy_growth_heatmap.length,
      yoy_region_heatmap: data.yoy_region_heatmap.length,
      tariff_heatmap: data.tariff_country_heatmap.length,
      margin_heatmap: data.margin_heatmap.length,
      seasonality_heatmap: data.seasonality_heatmap.length,
      competitor_donut: data.competitor_share_donut.length,
      unit_scatter: data.unit_price_scatter.length,
      duty_bubble: data.duty_vs_margin_bubble.length,
      fta_region: data.fta_coverage_by_region.length,
      landed_stacked: data.landed_cost_stacked_bar.length,
      marketplace_cat: data.marketplace_by_category.length,
      order_funnel: data.order_status_funnel.length,
      orders_time: data.orders_over_time.length,
    };

    if ((widgetDataLength[w.id] ?? 1) === 0) {
      return (
        <Panel title={w.title}>
          <EmptyState
            title="No records match current filter"
            description="Clear the destination filter or expand the year window to visualize this series."
          />
        </Panel>
      );
    }

    if (w.id === "demand_trend") {
      return (
        <EChartBox
          title="Demand trend line"
          subtitle={`Import pool & unit pricing for HS ${data.hs_code} (${currency})`}
          height={290}
          csvRows={data.demand_trend_line}
          fileBaseName={`demand-trend-${data.hs_code}`}
          option={{
            tooltip: { trigger: "axis" },
            legend: { bottom: 0 },
            grid: { left: 64, right: 56, top: 24, bottom: 48 },
            xAxis: { type: "category", data: data.demand_trend_line.map((r) => r.period) },
            yAxis: [
              { type: "value", name: currency, axisLabel: { formatter: (v: number) => `${(v / 1e6).toFixed(0)}M` } },
              { type: "value", name: "Unit", splitLine: { show: false } },
            ],
            series: [
              { name: `Imports (${currency})`, type: "line", smooth: true, itemStyle: { color: "#0F766E" }, data: data.demand_trend_line.map((r) => r.import_value) },
              { name: `Unit price (${currency})`, type: "line", yAxisIndex: 1, smooth: true, itemStyle: { color: "#E8A33D" }, data: data.demand_trend_line.map((r) => r.avg_unit_value) },
            ],
          }}
        />
      );
    }

    if (w.id === "import_pool") {
      const regSet = new Set<string>();
      data.import_pool_area.forEach((r) => Object.keys(r.regions).forEach((k) => regSet.add(k)));
      const regions = Array.from(regSet);
      return (
        <EChartBox
          title="Import pool by region"
          subtitle="Regional demand area trend"
          height={290}
          csvRows={data.import_pool_area.map((r) => ({ period: r.period, ...r.regions }))}
          fileBaseName={`import-pool-${data.hs_code}`}
          option={{
            tooltip: { trigger: "axis" },
            legend: { bottom: 0 },
            grid: { left: 64, right: 20, top: 20, bottom: 48 },
            xAxis: { type: "category", boundaryGap: false, data: data.import_pool_area.map((r) => r.period) },
            yAxis: { type: "value", axisLabel: { formatter: (v: number) => `${(v / 1e6).toFixed(0)}M` } },
            series: regions.map((reg) => ({
              name: reg,
              type: "line",
              stack: "pool",
              smooth: true,
              areaStyle: { opacity: 0.35 },
              data: data.import_pool_area.map((r) => r.regions[reg] ?? 0),
            })),
          }}
        />
      );
    }

    if (w.id === "product_heatmap") {
      const rows = data.product_country_heatmap;
      const xs = Array.from(new Set(rows.map((r) => r.iso2)));
      const ys = Array.from(new Set(rows.map((r) => `${r.hs_code} ${r.hs_title}`)));
      const maxV = Math.max(20, ...rows.map((r) => r.import_value_m));
      return (
        <EChartBox
          title="Product × Country demand heatmap"
          subtitle={`Imports (${currency}M) across active HS chapters — click cell to inspect country`}
          height={310}
          csvRows={rows}
          fileBaseName={`product-country-heatmap-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            tooltip: { formatter: (p: { value: [number, number, number] }) => `${ys[p.value[1]]}<br/>${xs[p.value[0]]}: <b>${p.value[2]}M</b>` },
            grid: { left: 190, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: 0, max: maxV, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: rows.map((r) => ({ value: [xs.indexOf(r.iso2), ys.indexOf(`${r.hs_code} ${r.hs_title}`), r.import_value_m], iso2: r.iso2 })), label: { show: true, fontSize: 10 } }],
          }}
        />
      );
    }

    if (w.id === "treemap_chapters") {
      return (
        <EChartBox
          title="Top HS chapters treemap"
          subtitle="Global trade concentration by HS chapter"
          height={310}
          csvRows={data.treemap_chapters}
          fileBaseName="treemap-hs-chapters"
          option={{
            tooltip: { formatter: (p: { name: string; value: number }) => `${p.name}: ${p.value.toLocaleString()} ${currency}` },
            series: [
              {
                type: "treemap",
                roam: false,
                breadcrumb: { show: false },
                label: { show: true, fontSize: 11 },
                color: ["#0F766E", "#378A81", "#E8A33D", "#375A9E", "#2F9E6E", "#6B8E78"],
                data: data.treemap_chapters.map((c) => ({ name: c.chapter, value: c.value })),
              },
            ],
          }}
        />
      );
    }

    if (w.id === "sankey_routes") {
      return (
        <EChartBox
          title="Global trade routes Sankey"
          subtitle={`Origin ${data.origin} → Region corridors → Destination import demand (${currency}M)`}
          height={310}
          fileBaseName={`sankey-routes-${data.hs_code}`}
          option={{
            tooltip: { trigger: "item", triggerOn: "mousemove" },
            series: [
              {
                type: "sankey",
                emphasis: { focus: "adjacency" },
                nodeGap: 10,
                lineStyle: { color: "gradient", curveness: 0.45, opacity: 0.45 },
                data: data.sankey_routes.nodes,
                links: data.sankey_routes.links,
              },
            ],
          }}
        />
      );
    }

    if (w.id === "radar_scoring") {
      return (
        <EChartBox
          title="Multi-factor market scoring radar"
          subtitle="Top destinations benchmarked across 6 normalized entry pillars"
          height={310}
          fileBaseName={`radar-scoring-${data.hs_code}`}
          option={{
            tooltip: { trigger: "item" },
            legend: { bottom: 0, textStyle: { fontSize: 11 } },
            radar: { indicator: data.radar_scoring.indicators, radius: "60%", center: ["50%", "44%"] },
            series: [{ type: "radar", data: data.radar_scoring.series.map((s) => ({ name: s.country, value: s.values, areaStyle: { opacity: 0.14 } })) }],
          }}
        />
      );
    }

    if (w.id === "yoy_country_heatmap") {
      const rows = data.yoy_growth_heatmap;
      const xs = Array.from(new Set(rows.map((r) => r.period))).sort();
      const ys = Array.from(new Set(rows.map((r) => r.country)));
      return (
        <EChartBox
          title="YoY growth heatmap (Country × Year)"
          subtitle="Click any tile to inspect country drawer"
          height={300}
          csvRows={rows}
          fileBaseName={`yoy-country-heatmap-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            tooltip: { formatter: (p: { value: [number, number, number] }) => `${ys[p.value[1]]} (${xs[p.value[0]]}): <b>${p.value[2]}%</b>` },
            grid: { left: 135, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: -15, max: 25, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: rows.map((r) => ({ value: [xs.indexOf(r.period), ys.indexOf(r.country), r.yoy_pct], iso2: r.iso2 })), label: { show: true, formatter: (p: { value: [number, number, number] }) => `${p.value[2]}%` } }],
          }}
        />
      );
    }

    if (w.id === "yoy_region_heatmap") {
      const rows = data.yoy_region_heatmap;
      const xs = Array.from(new Set(rows.map((r) => r.period))).sort();
      const ys = Array.from(new Set(rows.map((r) => r.region)));
      return (
        <EChartBox
          title="YoY growth heatmap by World Bank region"
          subtitle="Regional momentum across reporting years"
          height={300}
          csvRows={rows}
          fileBaseName={`yoy-region-heatmap-${data.hs_code}`}
          option={{
            tooltip: { formatter: (p: { value: [number, number, number] }) => `${ys[p.value[1]]} (${xs[p.value[0]]}): <b>${p.value[2]}%</b>` },
            grid: { left: 165, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: -10, max: 20, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: rows.map((r) => [xs.indexOf(r.period), ys.indexOf(r.region), r.yoy_pct]), label: { show: true, formatter: (p: { value: [number, number, number] }) => `${p.value[2]}%` } }],
          }}
        />
      );
    }

    if (w.id === "tariff_heatmap") {
      const rows = data.tariff_country_heatmap;
      const xs = ["MFN %", "Effective %", "FTA Saving pts", "VAT %"];
      const ys = rows.map((r) => r.country);
      const pts: { value: [number, number, number]; iso2: string }[] = [];
      rows.forEach((r, idx) => {
        pts.push({ value: [0, idx, r.mfn_pct], iso2: r.iso2 });
        pts.push({ value: [1, idx, r.effective_pct], iso2: r.iso2 });
        pts.push({ value: [2, idx, r.saving_pts], iso2: r.iso2 });
        pts.push({ value: [3, idx, r.vat_pct], iso2: r.iso2 });
      });
      return (
        <EChartBox
          title="Tariff & VAT heatmap by country"
          subtitle="Click cell to open destination duty profile"
          height={310}
          csvRows={rows}
          fileBaseName={`tariff-heatmap-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            grid: { left: 135, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: 0, max: 25, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: pts, label: { show: true, formatter: (p: { value: [number, number, number] }) => `${p.value[2]}%` } }],
          }}
        />
      );
    }

    if (w.id === "margin_heatmap") {
      const rows = data.margin_heatmap;
      const xs = ["FOB Margin %", "CIF Margin %", "DDP Margin %"];
      const ys = rows.map((r) => r.country);
      const pts: { value: [number, number, number]; iso2: string }[] = [];
      rows.forEach((r, idx) => {
        pts.push({ value: [0, idx, r.FOB], iso2: r.iso2 });
        pts.push({ value: [1, idx, r.CIF], iso2: r.iso2 });
        pts.push({ value: [2, idx, r.DDP], iso2: r.iso2 });
      });
      return (
        <EChartBox
          title="Net margin % heatmap by Incoterm"
          subtitle="Comparing exporter FOB vs CIF vs DDP delivered margins"
          height={300}
          csvRows={rows}
          fileBaseName={`margin-heatmap-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            grid: { left: 135, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: -5, max: 35, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: pts, label: { show: true, formatter: (p: { value: [number, number, number] }) => `${p.value[2]}%` } }],
          }}
        />
      );
    }

    if (w.id === "seasonality_heatmap") {
      const rows = data.seasonality_heatmap;
      const xs = ["Q1", "Q2", "Q3", "Q4"];
      const ys = Array.from(new Set(rows.map((r) => r.country)));
      return (
        <EChartBox
          title="Seasonality heatmap (Quarter × Country)"
          subtitle="Seasonal import index (100 = annual baseline)"
          height={300}
          csvRows={rows}
          fileBaseName={`seasonality-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            grid: { left: 135, right: 20, top: 18, bottom: 52 },
            xAxis: { type: "category", data: xs },
            yAxis: { type: "category", data: ys },
            visualMap: { min: 80, max: 130, orient: "horizontal", left: "center", bottom: 4, inRange: { color: palette } },
            series: [{ type: "heatmap", data: rows.map((r) => ({ value: [xs.indexOf(r.quarter), ys.indexOf(r.country), r.index_pct], iso2: r.iso2 })), label: { show: true } }],
          }}
        />
      );
    }

    if (w.id === "competitor_donut") {
      return (
        <EChartBox
          title="Competitor export share"
          subtitle={`Origin shares for HS ${data.hs_code}`}
          height={290}
          csvRows={data.competitor_share_donut}
          fileBaseName={`competitor-share-${data.hs_code}`}
          option={{
            tooltip: { trigger: "item", formatter: "{b}: {d}%" },
            legend: { bottom: 0 },
            color: ["#0F766E", "#E8A33D", "#378A81", "#2F9E6E", "#375A9E", "#B76E5D"],
            series: [{ type: "pie", radius: ["44%", "70%"], center: ["50%", "42%"], data: data.competitor_share_donut.map((c) => ({ name: `${c.iso2} ${c.name}`, value: c.share_pct })) }],
          }}
        />
      );
    }

    if (w.id === "unit_scatter") {
      return (
        <EChartBox
          title="Unit price vs import volume scatter"
          subtitle={`(${currency}) positioning`}
          height={290}
          csvRows={data.unit_price_scatter}
          fileBaseName={`unit-scatter-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            tooltip: { formatter: (p: { data: { name: string; value: number[] } }) => `${p.data.name}<br/>Pool: ${p.data.value[0]}M<br/>Unit: ${p.data.value[1]} ${currency}` },
            xAxis: { type: "value", name: `${currency} M` },
            yAxis: { type: "value", name: `Unit (${currency})` },
            series: [{ type: "scatter", symbolSize: 13, itemStyle: { color: "#0F766E" }, data: data.unit_price_scatter.map((r) => ({ name: r.country, iso2: r.iso2, value: [r.import_value_m, r.unit_value, r.yoy_pct] })) }],
          }}
        />
      );
    }

    if (w.id === "duty_bubble") {
      const maxPool = Math.max(10, ...data.duty_vs_margin_bubble.map((r) => r.import_value_m));
      return (
        <EChartBox
          title="Duty vs margin bubble matrix"
          subtitle="Bubble size proportional to import pool"
          height={290}
          csvRows={data.duty_vs_margin_bubble}
          fileBaseName={`duty-bubble-${data.hs_code}`}
          onPointClick={handlePointCountryClick}
          option={{
            xAxis: { type: "value", name: "Eff. duty %" },
            yAxis: { type: "value", name: "Margin %" },
            series: [{
              type: "scatter",
              symbolSize: (val: number[]) => 12 + Math.sqrt((val[2] ?? 1) / maxPool) * 32,
              itemStyle: { color: "#E8A33D", opacity: 0.85 },
              data: data.duty_vs_margin_bubble.map((r) => ({ name: r.country, iso2: r.iso2, value: [r.duty_pct, r.margin_pct, r.import_value_m, r.agreement] })),
            }],
          }}
        />
      );
    }

    if (w.id === "fta_region") {
      return (
        <EChartBox
          title="FTA coverage by region"
          subtitle="In force vs signed pending vs MFN"
          height={290}
          csvRows={data.fta_coverage_by_region}
          fileBaseName="fta-coverage-region"
          option={{
            tooltip: { trigger: "axis" },
            legend: { bottom: 0 },
            grid: { left: 110, right: 20, top: 18, bottom: 48 },
            xAxis: { type: "value" },
            yAxis: { type: "category", data: data.fta_coverage_by_region.map((r) => r.region) },
            series: [
              { name: "In force", type: "bar", stack: "cov", itemStyle: { color: "#2F9E6E" }, data: data.fta_coverage_by_region.map((r) => r.in_force) },
              { name: "Pending", type: "bar", stack: "cov", itemStyle: { color: "#E8A33D" }, data: data.fta_coverage_by_region.map((r) => r.pending) },
              { name: "MFN", type: "bar", stack: "cov", itemStyle: { color: "#D6CEC2" }, data: data.fta_coverage_by_region.map((r) => r.mfn_only) },
            ],
          }}
        />
      );
    }

    if (w.id === "landed_stacked") {
      return (
        <EChartBox
          title="Landed-cost composition across top destinations"
          subtitle={`Per-unit buildup (${currency})`}
          height={310}
          csvRows={data.landed_cost_stacked_bar}
          fileBaseName={`landed-stacked-${data.hs_code}`}
          option={{
            tooltip: { trigger: "axis" },
            legend: { bottom: 0 },
            xAxis: { type: "category", data: data.landed_cost_stacked_bar.map((r) => r.country) },
            yAxis: { type: "value", name: currency },
            series: [
              { name: "Factory", type: "bar", stack: "lc", itemStyle: { color: "#1F2933" }, data: data.landed_cost_stacked_bar.map((r) => r.factory) },
              { name: "Freight", type: "bar", stack: "lc", itemStyle: { color: "#0F766E" }, data: data.landed_cost_stacked_bar.map((r) => r.freight) },
              { name: "Insurance", type: "bar", stack: "lc", itemStyle: { color: "#6B8E78" }, data: data.landed_cost_stacked_bar.map((r) => r.insurance) },
              { name: "Duty & CBAM", type: "bar", stack: "lc", itemStyle: { color: "#E8A33D" }, data: data.landed_cost_stacked_bar.map((r) => r.duty_cbam) },
              { name: "Spread", type: "bar", stack: "lc", itemStyle: { color: "#2F9E6E" }, data: data.landed_cost_stacked_bar.map((r) => Math.max(0, r.margin)) },
            ],
          }}
        />
      );
    }

    if (w.id === "marketplace_cat") {
      return (
        <EChartBox
          title="Marketplace by category"
          height={260}
          csvRows={data.marketplace_by_category}
          fileBaseName="marketplace-categories"
          option={{
            tooltip: { trigger: "axis" },
            xAxis: { type: "category", data: data.marketplace_by_category.map((r) => r.category.replace(/_/g, " ")) },
            yAxis: { type: "value" },
            series: [{ type: "bar", barWidth: 28, itemStyle: { color: "#0F766E", borderRadius: [6, 6, 0, 0] }, data: data.marketplace_by_category.map((r) => r.count) }],
          }}
        />
      );
    }

    if (w.id === "order_funnel") {
      return (
        <EChartBox
          title="Order status funnel"
          height={260}
          csvRows={data.order_status_funnel}
          fileBaseName="order-funnel"
          option={{
            tooltip: { trigger: "item" },
            color: ["#0F766E", "#378A81", "#E8A33D", "#2F9E6E"],
            series: [{ type: "funnel", left: "10%", width: "80%", data: data.order_status_funnel.map((r) => ({ name: r.stage, value: r.count })) }],
          }}
        />
      );
    }

    if (w.id === "orders_time") {
      return (
        <EChartBox
          title="Orders over time"
          height={260}
          csvRows={data.orders_over_time}
          fileBaseName="orders-over-time"
          option={{
            tooltip: { trigger: "axis" },
            xAxis: { type: "category", data: data.orders_over_time.map((r) => r.month) },
            yAxis: [{ type: "value", name: currency }, { type: "value", name: "Cnt" }],
            series: [
              { name: `Value (${currency})`, type: "bar", itemStyle: { color: "#0F766E" }, data: data.orders_over_time.map((r) => r.value) },
              { name: "Orders", type: "line", yAxisIndex: 1, itemStyle: { color: "#E8A33D" }, data: data.orders_over_time.map((r) => r.count) },
            ],
          }}
        />
      );
    }

    return null;
  };

  return (
    <div className="space-y-6 page-enter">
      {/* Top Toolbar: Tabs + Shared Filters + Color Scale + Saved Dashboards */}
      <Panel flat className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4 shadow-[var(--shadow)]">
        <Tabs
          tabs={reportTabs.map((t) => ({ id: t.id, label: t.label }))}
          value={subTab}
          onChange={(id) => {
            setSubTab(id);
            setCustomWidgets(null);
          }}
        />

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="w-[185px]">
              <SelectCombobox
                ariaLabel="Filter destination"
                variant="pill"
                options={countryOptions}
                value={destFilter}
                onChange={setDestFilter}
                placeholder="All destinations"
              />
            </div>
            <div className="w-[95px]">
              <SelectCombobox
                ariaLabel="From year"
                variant="pill"
                searchable={false}
                options={yearOptions}
                value={fromYear}
                onChange={setFromYear}
              />
            </div>
            <div className="w-[95px]">
              <SelectCombobox
                ariaLabel="To year"
                variant="pill"
                searchable={false}
                options={yearOptions}
                value={toYear}
                onChange={setToYear}
              />
            </div>
            <div className="w-[105px]">
              <SelectCombobox
                ariaLabel="Display currency"
                variant="pill"
                options={currencyOptions}
                value={currency}
                onChange={setCurrency}
              />
            </div>
            <div className="flex items-center gap-1">
              {Object.entries(COLOR_SCALES).map(([key, sc]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setColorScale(key)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                    colorScale === key
                      ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                      : "border-[var(--line)] text-[var(--muted)]"
                  }`}
                >
                  {sc.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant={layoutEditing ? "primary" : "ghost"} onClick={() => setLayoutEditing((v) => !v)}>
              <LayoutGrid className="h-3.5 w-3.5" />
              {layoutEditing ? "Done customizing" : "Reorder / Resize"}
            </Button>
            <Button size="sm" variant="primary" onClick={() => setSaveModalOpen(true)}>
              <Save className="h-3.5 w-3.5" />
              Save &amp; Share
            </Button>
          </div>
        </div>

        {/* Saved Dashboards Bar */}
        {(savedQuery.data?.length ?? 0) > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--line)] pt-3 text-[12px]">
            <span className="font-semibold text-[var(--muted)]">Saved views:</span>
            {savedQuery.data!.map((rep) => (
              <div
                key={rep.id}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/65 px-3 py-1"
              >
                <button
                  type="button"
                  onClick={() => {
                    if (rep.config_json?.subTab) setSubTab(rep.config_json.subTab);
                    if (rep.config_json?.colorScale) setColorScale(rep.config_json.colorScale);
                    if (rep.config_json?.widgets) {
                      setCustomWidgets(
                        rep.config_json.widgets.map((w) => ({
                          id: w.id,
                          title: w.title,
                          w: ([4, 6, 8, 12].includes(w.w) ? w.w : 6) as 4 | 6 | 8 | 12,
                        }))
                      );
                    }
                    toast({ title: `Loaded dashboard "${rep.name}"`, tone: "info" });
                  }}
                  className="font-medium text-[var(--ink)] hover:text-[var(--brand)]"
                >
                  {rep.name}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const url = `${window.location.origin}/reports?share=${rep.share_token}`;
                    void navigator.clipboard?.writeText(url);
                    toast({ title: "Copied shareable link", description: url, tone: "success" });
                  }}
                  title="Copy share link"
                  className="text-[var(--brand)] hover:opacity-80"
                >
                  <Share2 className="h-3 w-3" />
                </button>
                <button
                  type="button"
                  onClick={() => deleteSavedMutation.mutate(rep.id)}
                  title="Delete saved dashboard"
                  className="text-[var(--muted)] hover:text-[var(--bad)]"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </Panel>

      {reportQuery.isError && (
        <div className="flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
          <span>Failed to load analytics: {(reportQuery.error as Error).message}</span>
          <Button size="sm" onClick={() => void reportQuery.refetch()}>
            Retry
          </Button>
        </div>
      )}

      {reportQuery.isLoading ? (
        <SkeletonRows rows={6} />
      ) : data ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {activeWidgets.map((w, idx) => {
            const spanClass =
              w.w === 12
                ? "lg:col-span-12"
                : w.w === 8
                ? "lg:col-span-8"
                : w.w === 4
                ? "lg:col-span-4"
                : "lg:col-span-6";
            return (
              <div
                key={w.id}
                draggable={layoutEditing}
                onDragStart={() => setDragIdx(idx)}
                onDragOver={(e) => {
                  if (layoutEditing) e.preventDefault();
                }}
                onDrop={() => handleDropReorder(idx)}
                className={`${spanClass} transition-all duration-200 ${
                  layoutEditing ? "ring-2 ring-[var(--brand)]/40 rounded-[14px] p-1" : ""
                }`}
              >
                {layoutEditing && (
                  <div className="mb-1.5 flex items-center justify-between rounded-lg bg-[var(--brand-soft)] px-2.5 py-1 text-[11px] font-semibold text-[var(--brand)]">
                    <span>Drag or resize: {w.title} ({w.w}/12 cols)</span>
                    <div className="flex items-center gap-1">
                      <button type="button" onClick={() => moveWidget(idx, -1)} className="rounded p-0.5 hover:bg-white/40">
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" onClick={() => moveWidget(idx, 1)} className="rounded p-0.5 hover:bg-white/40">
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" onClick={() => cycleWidgetWidth(idx)} className="rounded bg-white/80 px-2 py-0.5 text-[10.5px]">
                        Width: {w.w}c
                      </button>
                    </div>
                  </div>
                )}
                {renderWidget(w)}
              </div>
            );
          })}
        </div>
      ) : null}

      <Modal
        open={saveModalOpen}
        onClose={() => setSaveModalOpen(false)}
        title="Save & share custom dashboard"
        subtitle="Persist your widget order, sizes, color scale & shareable permalink"
      >
        <div className="space-y-3.5">
          <InputField label="Dashboard name">
            <input
              value={dashboardName}
              onChange={(e) => setDashboardName(e.target.value)}
              placeholder={`Q4 ${hsCode} Executive Overview`}
              className={inputClass}
            />
          </InputField>
          <InputField label="Notes (optional)">
            <input
              value={dashboardDesc}
              onChange={(e) => setDashboardDesc(e.target.value)}
              placeholder="Custom layout with heatmap & Sankey corridor view"
              className={inputClass}
            />
          </InputField>
          <div className="flex items-center gap-2 text-[12px] text-[var(--muted)]">
            <Badge tone="blue">{activeWidgets.length} widgets</Badge>
            <Badge tone="neutral">Palette: {COLOR_SCALES[colorScale]?.label}</Badge>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setSaveModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={saveMutation.isPending}
              disabled={!dashboardName.trim()}
              onClick={() =>
                saveMutation.mutate({
                  name: dashboardName,
                  description: dashboardDesc,
                  is_shared: false,
                  config_json: {
                    subTab,
                    colorScale,
                    hsCode,
                    origin: originCountry,
                    widgets: activeWidgets.map((w, order) => ({ ...w, order })),
                  },
                })
              }
            >
              Save &amp; generate link
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
