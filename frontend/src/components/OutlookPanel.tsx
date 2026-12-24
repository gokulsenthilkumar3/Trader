"use client";

import React, { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { Badge, EmptyState, Panel } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatMoney } from "@/lib/format";

/** Past (reported years), present (latest year and who supplies it) and a labelled extrapolation for one market. */
export function OutlookPanel({ hsCode, destination, currency }: { hsCode: string; destination: string; currency: string }) {
  const q = useQuery({
    queryKey: ["trade-outlook", hsCode, destination],
    queryFn: () => api.getTradeOutlook(hsCode, destination),
    enabled: Boolean(destination),
    retry: false,
  });
  const d = q.data;

  const option = useMemo(() => {
    if (!d) return {};
    const years = [...d.history.map((h) => String(h.year)), ...d.projection.map((p) => `${p.year} (est.)`)];
    const actual = d.history.map((h) => h.value_usd / 1e6);
    const pad = d.projection.map(() => null);
    const proj = [
      ...d.history.map((_, i) => (i === d.history.length - 1 ? actual[i] : null)),
      ...d.projection.map((p) => p.value_usd / 1e6),
    ];
    return {
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "-" : `$${v.toFixed(1)}M`) },
      legend: { bottom: 0, data: ["Reported", "Extrapolated"] },
      grid: { left: 54, right: 16, top: 18, bottom: 44 },
      xAxis: { type: "category", data: years },
      yAxis: { type: "value", name: "USD m" },
      series: [
        { name: "Reported", type: "line", data: [...actual, ...pad], symbolSize: 8, lineStyle: { width: 3 } },
        { name: "Extrapolated", type: "line", data: proj, lineStyle: { type: "dashed", width: 2 } },
      ],
    };
  }, [d]);

  return (
    <Panel
      title={`Past, present & outlook · HS ${hsCode} into ${destination}`}
      subtitle="Reported imports, who supplies the market today, and a simple extrapolation"
    >
      {q.isLoading ? (
        <div className="h-40 animate-pulse rounded-xl bg-[var(--surface-2)]" />
      ) : q.isError || !d ? (
        q.error instanceof ApiError && q.error.status === 404 ? (
          <EmptyState title="No import history for this market" description="This product has no reported imports for the selected destination." />
        ) : (
          <EmptyState title="Could not load the outlook" description={q.error instanceof Error ? q.error.message : "Please try again shortly."} />
        )
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <div>
            <EChartBox title="Imports by year" option={option} height={250} fileBaseName={`outlook-${hsCode}-${destination}`} />
            {d.projection_confidence === "low" && (
              <p className="mt-2 text-[11.5px] font-medium text-[#B26B00]">Low confidence: few years of data or very uneven growth, so treat the extrapolation as a rough guide only.</p>
            )}
            {d.projection_method && <p className="mt-2 text-[11px] leading-4 text-[var(--muted)]">{d.projection_method}</p>}
            {d.projection.length > 0 && (
              <p className="mt-1 text-[11px] text-[var(--muted)]">
                {d.projection[0].year}: {formatMoney(d.projection[0].low_usd, currency)} to {formatMoney(d.projection[0].high_usd, currency)} range.
              </p>
            )}
          </div>
          <div>
            <div className="mb-2 flex items-center gap-2 text-[13px] font-semibold text-[var(--ink)]">
              Who supplies {destination} today <Badge tone="blue">{d.history[d.history.length - 1].year}</Badge>
            </div>
            {d.top_suppliers.length === 0 ? (
              <p className="text-[12px] text-[var(--muted)]">No supplier above $100k reported.</p>
            ) : (
              <ul className="space-y-1.5">
                {d.top_suppliers.map((s) => (
                  <li key={s.iso2} className="flex items-center gap-2 text-[12.5px]">
                    <span className="w-6 text-center">{s.flag}</span>
                    <span className="w-20 shrink-0 truncate text-[var(--ink)] sm:w-32">{s.name}</span>
                    <span className="relative h-2 min-w-6 flex-1 overflow-hidden rounded-full bg-[var(--surface-2)]">
                      <span className="absolute inset-y-0 left-0 rounded-full bg-[var(--brand)]" style={{ width: `${Math.min(100, s.share_pct)}%` }} />
                    </span>
                    <span className="num w-24 shrink-0 text-right text-[var(--muted)] sm:w-28">
                      {formatMoney(s.value_usd, currency)} · {s.share_pct}%
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-[11px] text-[var(--muted)]">{d.source}</p>
          </div>
        </div>
      )}
    </Panel>
  );
}
