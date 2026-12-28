"use client";

import React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import { Badge, Button, Drawer, SkeletonRows, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { fieldSourceLabel, formatMoney } from "@/lib/format";
import { CheckCircle2, ExternalLink, RefreshCw, ShieldAlert } from "lucide-react";

export function CountryDrawer() {
  const { drawerCountryIso, closeCountryDrawer, currency, hsCode, originCountry, perspective } =
    useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const fxQuery = useQuery({
    queryKey: ["fx-rates"],
    queryFn: () => api.getFxRates(),
  });

  const profileQuery = useQuery({
    queryKey: ["country-profile", drawerCountryIso],
    queryFn: () => api.getCountryProfile(drawerCountryIso!),
    enabled: Boolean(drawerCountryIso),
  });

  const verdictQuery = useQuery({
    queryKey: ["country-verdict", hsCode, originCountry, drawerCountryIso, perspective],
    queryFn: () =>
      api.getCountryVerdict({
        hs_code: hsCode,
        origin: originCountry,
        destination: drawerCountryIso!,
        perspective,
      }),
    enabled: Boolean(drawerCountryIso),
  });

  const ingestMutation = useMutation({
    mutationFn: () =>
      api.triggerOnDemandIngestion({
        hs_code: hsCode,
        origin: originCountry,
        destination: drawerCountryIso ?? undefined,
        force_refresh: true,
      }),
    onSuccess: (res) => {
      toast({
        title: `Live data refreshed (${drawerCountryIso})`,
        description: `${res.records_ingested} new Comtrade flows, ${res.tariffs_refreshed} tariff updates.`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["country-profile", drawerCountryIso] });
      void queryClient.invalidateQueries({ queryKey: ["country-verdict"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (e: Error) => {
      toast({ title: "Refresh failed", description: e.message, tone: "error" });
    },
  });

  if (!drawerCountryIso) return null;

  const rates = fxQuery.data?.rates;
  const prof = profileQuery.data;
  const v = verdictQuery.data?.verdict;

  return (
    <Drawer
      open={Boolean(drawerCountryIso)}
      onClose={closeCountryDrawer}
      title={
        prof
          ? `${prof.country.flag_emoji} ${prof.country.name} (${prof.country.iso2})`
          : `Country ${drawerCountryIso}`
      }
      subtitle={
        prof
          ? `${prof.country.region} · ${prof.country.capital_city || prof.country.iso3} · Updated ${prof.period ?? "live"}`
          : "Loading country trade profile…"
      }
      headerActions={
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="ghost"
            loading={ingestMutation.isPending}
            onClick={() => ingestMutation.mutate()}
          >
            <RefreshCw className="h-3 w-3" />
            Refresh
          </Button>
          <Link
            href={`/countries/${drawerCountryIso}`}
            onClick={closeCountryDrawer}
            className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)] px-3 py-1.5 text-[12px] font-medium text-[var(--brand)] hover:border-[var(--brand)]"
          >
            Full page
            <ExternalLink className="h-3 w-3" />
          </Link>
        </div>
      }
    >
      {profileQuery.isLoading && <SkeletonRows rows={4} />}

      {profileQuery.isError && (
        <div className="rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 p-4 text-[13px] text-[#A8382E]">
          Failed to load profile for {drawerCountryIso}.
          <div className="mt-2">
            <Button size="sm" onClick={() => void profileQuery.refetch()}>
              Retry
            </Button>
          </div>
        </div>
      )}

      {v && (
        <div className="rounded-[14px] border border-[var(--brand)]/35 bg-[var(--brand-soft)]/50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Badge
                tone={
                  v.verdict === "Strong"
                    ? "positive"
                    : v.verdict === "Watch"
                    ? "warning"
                    : "risk"
                }
              >
                {v.verdict === "Strong" ? (
                  <CheckCircle2 className="h-3 w-3" />
                ) : (
                  <ShieldAlert className="h-3 w-3" />
                )}
                Verdict: {v.verdict}
              </Badge>
              <Badge tone="blue">Best Incoterm: {v.best_incoterm}</Badge>
            </div>
            <span className="text-[11px] font-medium text-[var(--muted)]">
              HS {hsCode} from {originCountry}
            </span>
          </div>
          <h3 className="mt-2 font-serif text-[16px] font-semibold text-[var(--ink)]">{v.headline}</h3>
          <ul className="mt-2 space-y-1 text-[12px] text-[var(--ink)]">
            {v.reasons.map((r, i) => (
              <li key={i}>• {r}</li>
            ))}
          </ul>
          <div className="mt-3 border-t border-[var(--line)] pt-2.5">
            <div className="text-[11.5px] font-semibold text-[var(--muted)]">
              Required documents
            </div>
            <div className="mt-1 flex flex-wrap gap-1.5">
              {v.required_documents.map((doc) => (
                <Badge key={doc} tone="neutral">
                  {doc}
                </Badge>
              ))}
            </div>
          </div>
          <div className="mt-3 border-t border-[var(--line)] pt-2.5">
            <div className="text-[11.5px] font-semibold text-[var(--muted)]">
              Step-by-step playbook to start selling
            </div>
            <div className="mt-1 space-y-1 text-[12px] text-[var(--ink)]">
              {v.step_by_step_guide.map((step, i) => (
                <div key={i}>{step}</div>
              ))}
            </div>
          </div>
        </div>
      )}

      {prof && (
        <>
          <div className="grid grid-cols-3 gap-3">
            <div className="stat-card p-3.5">
              <div className="text-[11.5px] text-[var(--muted)]">Tracked imports</div>
              <div className="mt-1 num font-serif text-[17px] font-semibold text-[var(--ink)]">
                {formatMoney(prof.total_imports_usd, currency, rates, true)}
              </div>
            </div>
            <div className="stat-card p-3.5">
              <div className="text-[11.5px] text-[var(--muted)]">Mean MFN tariff</div>
              <div className="mt-1 num font-serif text-[17px] font-semibold text-[var(--brand)]">
                {prof.country.applied_tariff_mean_pct}%
              </div>
            </div>
            <div className="stat-card p-3.5">
              <div className="text-[11.5px] text-[var(--muted)]">VAT / GST</div>
              <div className="mt-1 num font-serif text-[17px] font-semibold text-[var(--ink)]">
                {prof.country.standard_vat_pct}%
              </div>
              <div className={`text-[10.5px] ${fieldSourceLabel(prof.country.field_sources, "standard_vat_pct").verified ? "text-[var(--muted)]" : "text-[var(--warn,#b45309)]"}`}>
                {fieldSourceLabel(prof.country.field_sources, "standard_vat_pct").text}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[var(--surface)] px-4 py-2.5 text-[12.5px]">
            <span className="text-[var(--muted)]">Region profile</span>
            <Link
              href={`/regions/${prof.country.region.toLowerCase().replace(/ /g, "-").replace(/&/g, "and")}`}
              onClick={closeCountryDrawer}
              className="font-semibold text-[var(--brand)] hover:underline"
            >
              {prof.country.region} →
            </Link>
          </div>

          <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4">
            <h3 className="mb-2 text-[14px] font-semibold text-[var(--ink)]">
              Top imported HS products ({prof.period ?? "Latest"})
            </h3>
            {prof.top_products.length === 0 ? (
              <p className="text-[12.5px] text-[var(--muted)]">
                No active product observations ingested yet. Click Refresh above to pull UN Comtrade.
              </p>
            ) : (
              <div className="space-y-2">
                {prof.top_products.slice(0, 5).map((p) => (
                  <div
                    key={p.hs_code}
                    className="flex items-center justify-between rounded-xl bg-[var(--surface-2)]/65 px-3 py-2 text-[12.5px]"
                  >
                    <div className="min-w-0 pr-3">
                      <div className="font-semibold text-[var(--ink)]">HS {p.hs_code}</div>
                      <div className="truncate text-[11.5px] text-[var(--muted)]">{p.title}</div>
                    </div>
                    <div className="shrink-0 text-right num">
                      <div className="font-semibold text-[var(--brand)]">
                        {formatMoney(p.trade_value_usd, currency, rates, true)}
                      </div>
                      <div className="text-[11px] text-[var(--good)]">
                        ▲{Math.abs(p.yoy_growth_pct).toFixed(1)}%
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4">
            <h3 className="mb-2 text-[14px] font-semibold text-[var(--ink)]">
              Trade agreements &amp; regulatory notices
            </h3>
            <div className="space-y-2 text-[12px]">
              {prof.agreements.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between rounded-lg bg-[var(--surface-2)]/65 px-3 py-2"
                >
                  <span className="font-medium text-[var(--ink)]">{a.name}</span>
                  <Badge tone={a.status === "in_force" ? "positive" : "warning"}>
                    {a.status === "in_force" ? "In force" : "Pending"}
                  </Badge>
                </div>
              ))}
              {[...prof.risks, ...prof.news].map((n) => (
                <div key={n.id} className="rounded-lg border border-[var(--line)] p-2.5">
                  <div className="font-semibold text-[var(--ink)]">{n.title}</div>
                  <p className="mt-0.5 text-[var(--muted)]">{n.summary}</p>
                </div>
              ))}
              {prof.agreements.length === 0 && prof.risks.length === 0 && prof.news.length === 0 && (
                <p className="text-[var(--muted)]">Standard MFN regime; no country-specific alerts recorded.</p>
              )}
            </div>
          </div>
        </>
      )}
    </Drawer>
  );
}
