"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Badge, Panel } from "@/components/ui";
import { api } from "@/lib/api";

/** Indicative sea / air options for a lane. Road is offered only across a shared land border; rail is not modelled, never invented. */
export function RouteOptionsPanel({ origin, destination }: { origin: string; destination: string }) {
  const q = useQuery({
    queryKey: ["route-options", origin, destination],
    queryFn: () => api.getRouteOptions(origin, destination),
    enabled: Boolean(origin && destination && origin !== destination),
    retry: false,
  });
  const d = q.data;
  return (
    <Panel title={`Transport options · ${origin} to ${destination}`} subtitle="Indicative distance and transit time, not a quote or schedule">
      {q.isLoading ? (
        <div className="h-24 animate-pulse rounded-xl bg-[var(--surface-2)]" />
      ) : q.isError || !d ? (
        <p className="text-[12.5px] text-[var(--muted)]">
          No route estimate for this pair{q.error instanceof Error ? `: ${q.error.message}` : ""}.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-3">
            {d.options.map((o) => (
              <div key={o.mode} className={`rounded-xl border border-[var(--line)] p-3 ${o.available ? "" : "opacity-70"}`}>
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-semibold text-[var(--ink)]">{o.label}</span>
                  {!o.available && <Badge tone="neutral">{o.mode === "ROAD" ? "No direct road route" : "Not modelled"}</Badge>}
                </div>
                {o.available && o.transit_days && (
                  <div className="mt-1 text-[12.5px] text-[var(--ink)]">
                    <span className="num font-semibold">{o.transit_days.min}-{o.transit_days.max} days</span>
                    {o.distance_km != null && <span className="text-[var(--muted)]"> · about {o.distance_km.toLocaleString()} km</span>}
                  </div>
                )}
                {o.benchmark && (
                  <div className="mt-1 text-[11.5px] text-[var(--muted)]">
                    Benchmark ${o.benchmark.rate_per_kg_usd}/kg, min ${o.benchmark.min_charge_usd}
                  </div>
                )}
                {o.notes.map((n) => (
                  <p key={n} className="mt-1.5 text-[11px] leading-4 text-[var(--muted)]">{n}</p>
                ))}
              </div>
            ))}
          </div>
          <p className="text-[11px] text-[var(--muted)]">{d.method}</p>
        </div>
      )}
    </Panel>
  );
}
