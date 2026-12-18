"use client";

import React, { useEffect, useMemo, useRef } from "react";
import * as echarts from "echarts";
import * as topojson from "topojson-client";
import worldAtlas from "world-atlas/countries-110m.json";
import type { CountrySummary, MarketOpportunityResult } from "@/lib/types";
import { formatMoney } from "@/lib/format";

let mapRegistered = false;

function ensureWorldMapRegistered() {
  if (mapRegistered) return;
  const topology = worldAtlas as unknown as Parameters<typeof topojson.feature>[0];
  const obj = (worldAtlas as unknown as { objects: { countries: Parameters<typeof topojson.feature>[1] } })
    .objects.countries;
  const geoJson = topojson.feature(topology, obj);
  echarts.registerMap("world", geoJson as unknown as Parameters<typeof echarts.registerMap>[1]);
  mapRegistered = true;
}

const NAME_ALIAS: Record<string, string> = {
  "United States of America": "US",
  "United Kingdom": "GB",
  "Viet Nam": "VN",
  Vietnam: "VN",
  "United Arab Emirates": "AE",
  "Korea, Rep.": "KR",
  "South Korea": "KR",
  "Russian Federation": "RU",
  Russia: "RU",
  "Turkiye": "TR",
  Turkey: "TR",
  "Iran, Islamic Rep.": "IR",
  "Egypt, Arab Rep.": "EG",
};

interface WorldChoroplethProps {
  markets: MarketOpportunityResult[];
  countries: CountrySummary[];
  currency: string;
  fxRates: Record<string, number>;
  onSelectCountry: (iso2: string) => void;
}

export function WorldChoropleth({
  markets,
  countries,
  currency,
  fxRates,
  onSelectCountry,
}: WorldChoroplethProps) {
  const elRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  // Map feature name in world-atlas -> ISO2 from live API countries list
  const { featureNameByIso2, iso2ByFeatureName } = useMemo(() => {
    const f2iso = new Map<string, string>();
    const iso2f = new Map<string, string>();
    const byNameLower = new Map<string, string>();
    for (const c of countries) {
      byNameLower.set(c.name.toLowerCase(), c.iso2);
    }
    const geoms = (
      worldAtlas as unknown as {
        objects: { countries: { geometries: { properties?: { name?: string } }[] } };
      }
    ).objects.countries.geometries;
    for (const g of geoms) {
      const fName = g.properties?.name;
      if (!fName) continue;
      const iso = NAME_ALIAS[fName] ?? byNameLower.get(fName.toLowerCase());
      if (iso) {
        f2iso.set(fName, iso);
        iso2f.set(iso, fName);
      }
    }
    return { featureNameByIso2: iso2f, iso2ByFeatureName: f2iso };
  }, [countries]);

  useEffect(() => {
    ensureWorldMapRegistered();
    if (!elRef.current) return;
    const chart = echarts.init(elRef.current);
    chartRef.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    const seriesData = markets.map((m) => ({
      name: featureNameByIso2.get(m.country_iso2) ?? m.country_name,
      value: m.scores.overall_priority_score,
      iso2: m.country_iso2,
      importUsd: m.import_value_usd,
      dutyPct: m.effective_duty_pct,
    }));

    chart.setOption({
      tooltip: {
        trigger: "item",
        backgroundColor: "#FFFFFF",
        borderColor: "#E8E1D6",
        textStyle: { color: "#1F2933", fontSize: 12 },
        formatter: (params: unknown) => {
          const p = params as { name: string; data?: { value?: number; importUsd?: number; dutyPct?: number } };
          if (!p.data || p.data.value === undefined) {
            return `<strong>${p.name}</strong><br/>No active trade flow selected`;
          }
          return `<strong>${p.name}</strong><br/>Opportunity score: <b>${p.data.value}/100</b><br/>Imports: ${formatMoney(p.data.importUsd ?? 0, currency, fxRates, true)}<br/>Effective duty: ${p.data.dutyPct}%`;
        },
      },
      visualMap: {
        min: 30,
        max: 95,
        left: 16,
        bottom: 12,
        text: ["High", "Low"],
        textStyle: { color: "#6B7280", fontSize: 11 },
        inRange: {
          color: ["#E8E1D6", "#99D5CD", "#0F766E"],
        },
        calculable: false,
      },
      series: [
        {
          name: "Opportunity score",
          type: "map",
          map: "world",
          roam: true,
          emphasis: {
            label: { show: false },
            itemStyle: { areaColor: "#E8A33D" },
          },
          itemStyle: {
            areaColor: "#F3EEE6",
            borderColor: "#FFFFFF",
            borderWidth: 0.7,
          },
          data: seriesData,
        },
      ],
    });

    chart.off("click");
    chart.on("click", (params: unknown) => {
      const p = params as { name?: string; data?: { iso2?: string } };
      const iso = p.data?.iso2 ?? (p.name ? iso2ByFeatureName.get(p.name) : undefined);
      if (iso) onSelectCountry(iso);
    });
  }, [markets, featureNameByIso2, iso2ByFeatureName, currency, fxRates, onSelectCountry]);

  return (
    <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4 shadow-[var(--shadow)]">
      <div className="mb-2 flex items-center justify-between">
        <div>
          <h3 className="text-[15px] font-semibold text-[var(--ink)]">Global opportunity map</h3>
          <p className="text-[12px] text-[var(--muted)]">
            Click any highlighted country to open its Opportunity Verdict &amp; profile drawer
          </p>
        </div>
      </div>
      <div
        ref={elRef}
        role="img"
        aria-label={`Global trade opportunity choropleth map showing ${markets.length} active destinations`}
        className="h-[300px] w-full"
      />
      {markets.length > 0 && (
        <ul className="sr-only">
          {markets.slice(0, 12).map((m) => (
            <li key={m.country_iso2}>
              {m.country_name}: score {m.scores.overall_priority_score}/100, imports{" "}
              {formatMoney(m.import_value_usd, currency, fxRates, true)}, duty {m.effective_duty_pct}%
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
