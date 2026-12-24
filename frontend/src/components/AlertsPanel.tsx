"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import { Badge, Button, EmptyState, InputField, Panel, inputClass, useToast } from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import type { AlertRuleItem } from "@/lib/types";

const KIND_LABEL: Record<AlertRuleItem["kind"], string> = {
  tariff_below: "Duty falls below (%)",
  tariff_above: "Duty rises above (%)",
  market_import_above: "Market imports exceed (USD)",
  restriction_change: "Trade-restriction status changes",
};

/** Create and monitor personal alerts. The API re-checks rules on a schedule; opening this list also checks them right away. */
export function AlertsPanel() {
  const { hsCode, originCountry, destCountry, isAuthenticated } = useWorkspace();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [kind, setKind] = useState<AlertRuleItem["kind"]>("tariff_below");
  const [threshold, setThreshold] = useState("5");
  const [dest, setDest] = useState(destCountry || "GB");
  const [channel, setChannel] = useState<"in_app" | "email">("in_app");
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});

  const list = useQuery({ queryKey: ["alerts"], queryFn: async () => {
      await api.evaluateAlerts().catch(() => undefined); // explicit, user-session-driven evaluation; the list itself is read-only
      return api.listAlerts();
    }, enabled: isAuthenticated, refetchInterval: 5 * 60_000 });
  const create = useMutation({
    mutationFn: api.createAlert,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["alerts"] });
      toast({ title: "Alert created", tone: "success" });
    },
    onError: (e: Error) => {
      setServerErrors(fieldErrorsOf(e));
      toast({ title: "Could not create alert", description: e.message, tone: "error" });
    },
  });
  const del = useMutation({
    mutationFn: api.deleteAlert,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["alerts"] }),
  });

  const needsThreshold = kind !== "restriction_change";
  const thresholdNum = Number(threshold);
  const destError = /^[A-Za-z]{2}$/.test(dest) ? "" : "Use a 2-letter country code, for example GB.";
  const thresholdError = !needsThreshold || (threshold.trim() !== "" && Number.isFinite(thresholdNum) && thresholdNum >= 0) ? "" : "Enter a number, 0 or more.";
  const valid = /^[A-Za-z]{2}$/.test(dest) && (!needsThreshold || (threshold.trim() !== "" && Number.isFinite(thresholdNum) && thresholdNum >= 0));

  return (
    <Panel title="My alerts" subtitle="Get notified when a tariff, market or restriction you care about changes">
      {!isAuthenticated ? (
        <EmptyState title="Sign in to set alerts" description="Alerts are saved to your organization account." />
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-5">
            <InputField label="Alert me when">
              <select value={kind} onChange={(e) => setKind(e.target.value as AlertRuleItem["kind"])} className={inputClass}>
                {Object.entries(KIND_LABEL).map(([k, l]) => (
                  <option key={k} value={k}>
                    {l}
                  </option>
                ))}
              </select>
            </InputField>
            <InputField label="Destination (ISO-2)" error={destError || serverErrors.destination_iso2}>
              <input value={dest} maxLength={2} onChange={(e) => { setServerErrors({}); setDest(e.target.value.toUpperCase()); }} className={inputClass} />
            </InputField>
            <InputField label={needsThreshold ? "Threshold" : "Threshold (n/a)"} error={thresholdError || serverErrors.threshold}>
              <input value={threshold} disabled={!needsThreshold} onChange={(e) => { setServerErrors({}); setThreshold(e.target.value); }} className={inputClass} inputMode="decimal" />
            </InputField>
            <InputField label="Notify by">
              <select value={channel} onChange={(e) => setChannel(e.target.value as "in_app" | "email")} className={inputClass}>
                <option value="in_app">In the app</option>
                <option value="email">Email (once, when triggered)</option>
              </select>
            </InputField>
            <div className="flex items-end">
              <Button
                variant="primary"
                className="w-full"
                loading={create.isPending}
                disabled={!valid}
                onClick={() =>
                  create.mutate({
                    name: `${KIND_LABEL[kind]} · ${dest}${kind !== "restriction_change" ? ` · HS ${hsCode}` : ""}`,
                    kind,
                    destination_iso2: dest,
                    origin_iso2: kind.startsWith("tariff") ? originCountry : undefined,
                    hs_code: kind === "restriction_change" ? undefined : hsCode,
                    threshold: needsThreshold ? thresholdNum : undefined,
                    channel,
                  })
                }
              >
                Add alert
              </Button>
            </div>
          </div>
          <p className="text-[11px] text-[var(--ink-muted)]">
            Tariff alerts watch HS {hsCode} from {originCountry}; market alerts watch HS {hsCode} imports into the destination.
          </p>
          {list.isError && <p className="text-[13px] text-[var(--risk)]">Could not load alerts: {(list.error as Error).message}</p>}
          {(list.data ?? []).length === 0 && !list.isLoading ? (
            <EmptyState title="No alerts yet" description="Add one above; it is checked each time you open this page." />
          ) : (
            <ul className="divide-y divide-[var(--line)]">
              {(list.data ?? []).map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                  <div>
                    <div className="flex items-center gap-2 text-[13px] font-semibold text-[var(--ink)]">
                      {a.description}
                      <Badge tone={a.triggered ? "positive" : "blue"}>{a.triggered ? "Triggered" : "Watching"}</Badge>
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {a.detail ?? "No data yet"} · {a.channel === "email" ? "email" : "in-app"}
                    </div>
                  </div>
                  <Button variant="ghost" onClick={() => del.mutate(a.id)}>
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
