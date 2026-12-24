"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertsPanel } from "@/components/AlertsPanel";
import { TeamPanel } from "@/components/TeamPanel";
import { KybPanel } from "@/components/KybPanel";
import { AppShell } from "@/components/AppShell";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  EmptyState,
  InputField,
  Panel,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  inputClass,
  useToast,
} from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import { cronError, emailError, httpsUrlError } from "@/lib/formChecks";
import { triggerServerExport } from "@/lib/export";
import {
  Calendar,
  Copy,
  Database,
  Download,
  FileSpreadsheet,
  KeyRound,
  Mail,
  PlugZap,
  RefreshCw,
  Send,
  Trash2,
  Webhook,
} from "lucide-react";

type IntKind = "api_key" | "webhook" | "scheduled_report" | "google_sheets" | "outlook";

export default function IntegrationsPage() {
  const { hsCode, originCountry, currency, isAuthenticated } = useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [kind, setKind] = useState<IntKind>("api_key");
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [scheduleCron, setScheduleCron] = useState("0 9 * * 1");
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [revealedSecret, setRevealedSecret] = useState<string | null>(null);

  const integrationsQuery = useQuery({
    queryKey: ["integrations"],
    queryFn: api.listIntegrations,
    enabled: isAuthenticated,
  });

  const readinessQuery = useQuery({
    queryKey: ["system-readiness"],
    queryFn: api.getReadiness,
    refetchInterval: 15_000,
  });

  const jobsQuery = useQuery({
    queryKey: ["ingestion-jobs"],
    queryFn: api.listIngestionJobs,
    enabled: isAuthenticated,
    refetchInterval: 10_000,
  });

  const freshnessQuery = useQuery({ queryKey: ["data-freshness"], queryFn: api.getDataFreshness });
  const dataSourcesQuery = useQuery({
    queryKey: ["data-sources"],
    queryFn: api.getDataSources,
  });

  const deliveriesQuery = useQuery({
    queryKey: ["webhook-deliveries"],
    queryFn: api.listWebhookDeliveries,
    enabled: isAuthenticated,
  });

  const auditLogsQuery = useQuery({
    queryKey: ["audit-logs"],
    queryFn: api.listAuditLogs,
    enabled: isAuthenticated,
  });

  const enqueueJobMutation = useMutation({
    mutationFn: () =>
      api.enqueueIngestionJob({
        hs_code: hsCode,
        origin: originCountry,
        force_refresh: true,
      }),
    onSuccess: (res) => {
      toast({
        title: `Queued ingestion job ${res.job_id}`,
        description: `HS ${res.hs_code} via ${res.dispatch_mode.replace(/_/g, " ")}`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["ingestion-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["system-readiness"] });
    },
    onError: (e: Error) => toast({ title: "Queue failed", description: e.message, tone: "error" }),
  });

  const oppsQuery = useQuery({
    queryKey: ["export-opportunity-rows", originCountry, hsCode],
    queryFn: () =>
      api.searchOpportunities({
        origin_country: originCountry,
        hs_code: hsCode,
        quantity: 1000,
        page: 1,
        pageSize: 50,
      }),
  });

  const needsTarget = kind === "webhook" || kind === "scheduled_report" || kind === "outlook";
  const needsCron = kind === "scheduled_report" || kind === "outlook";
  const targetError = !needsTarget || target.trim() === "" ? "" : kind === "webhook" ? httpsUrlError(target) : emailError(target);
  const cronErr = needsCron ? cronError(scheduleCron) : "";

  const createMutation = useMutation({
    mutationFn: api.createIntegration,
    onSuccess: (res) => {
      setName("");
      setTarget("");
      setServerErrors({});
      if (res.secret_once) setRevealedSecret(res.secret_once);
      toast({ title: `Created ${res.name}`, description: res.kind.replace(/_/g, " "), tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["integrations"] });
    },
    onError: (e: Error) => {
      setServerErrors(fieldErrorsOf(e));
      toast({ title: "Creation error", description: e.message, tone: "error" });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteIntegration,
    onSuccess: () => {
      toast({ title: "Integration removed", tone: "info" });
      void queryClient.invalidateQueries({ queryKey: ["integrations"] });
    },
  });

  const testMutation = useMutation({
    mutationFn: api.testIntegration,
    onSuccess: (res) => {
      toast({
        title: `Test event dispatched (${res.status})`,
        description: `Timestamp ${res.triggered_at.slice(0, 19)}Z`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["integrations"] });
      void queryClient.invalidateQueries({ queryKey: ["webhook-deliveries"] });
      void queryClient.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });

  const kindOptions: SelectOption[] = useMemo(
    () => [
      { value: "api_key", label: "REST API Key (Partner ERP Sync)" },
      { value: "webhook", label: "Webhook Endpoint (RFQ / Price Alerts)" },
      { value: "scheduled_report", label: "Scheduled Email Digest" },
      { value: "google_sheets", label: "Google Sheets Live CSV Connector" },
      { value: "outlook", label: "Outlook Calendar & Digest Feed" },
    ],
    []
  );

  const exportRows = useMemo(
    () =>
      (oppsQuery.data?.items ?? []).map((m) => ({
        iso2: m.country_iso2,
        country: m.country_name,
        region: m.region,
        import_value_usd: m.import_value_usd,
        import_quantity: m.import_quantity,
        unit: m.quantity_unit,
        yoy_growth_pct: m.yoy_growth_pct,
        effective_duty_pct: m.effective_duty_pct,
        margin_pct: m.scores.margin_pct,
        score: m.scores.overall_priority_score,
        verdict: m.verdict?.verdict ?? "Watch",
      })),
    [oppsQuery.data?.items]
  );

  return (
    <AppShell
      title="Exports, Webhooks & Integrations"
      subtitle="Export CSV, XLSX, PDF, or Outlook ICS reports; manage API keys, webhooks, Google Sheets feeds & schedules"
      activeSection="integrations"
    >
      <div className="space-y-6 page-enter">
        <AlertsPanel />
        <KybPanel />
        <TeamPanel />
        {/* Direct Multi-Format Export Center */}
        <Panel
          title="Multi-format export hub"
          subtitle={`Export active HS ${hsCode} market opportunities & verdicts from ${originCountry} (${currency})`}
        >
          <div className="flex flex-wrap gap-2.5">
            {(
              [
                { fmt: "csv", label: "Download CSV Spreadsheet" },
                { fmt: "xlsx", label: "Download Excel (.XLSX)" },
                { fmt: "pdf", label: "Download PDF Executive Brief" },
                { fmt: "ics", label: "Outlook Calendar Schedule (.ICS)" },
              ] as const
            ).map((btn) => (
              <Button
                key={btn.fmt}
                variant="secondary"
                disabled={exportRows.length === 0 && btn.fmt !== "ics"}
                onClick={() =>
                  void triggerServerExport({
                    format: btn.fmt,
                    title: `TradeBridge Export Analysis HS ${hsCode}`,
                    subtitle: `Origin ${originCountry} · ${exportRows.length} tracked markets`,
                    summary_lines: [
                      `Product: HS ${hsCode} from ${originCountry}`,
                      `Display currency: ${currency}`,
                      `Records exported: ${exportRows.length}`,
                    ],
                    rows: exportRows,
                  })
                }
              >
                <Download className="h-3.5 w-3.5 text-[var(--brand)]" />
                {btn.label}
              </Button>
            ))}
          </div>
        </Panel>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Create Integration */}
          <div className="lg:col-span-5">
            <Panel
              title="Configure connector or key"
              subtitle="Create API tokens, webhooks, email digests, Google Sheets feeds, or Outlook ICS"
            >
              <div className="space-y-3.5">
                <InputField label="Integration type">
                  <SelectCombobox
                    searchable={false}
                    options={kindOptions}
                    value={kind}
                    onChange={(v) => setKind(v as IntKind)}
                  />
                </InputField>

                <InputField label="Connector label" error={serverErrors.name}>
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Weekly UK/US Export Digest or SAP Sync"
                    className={inputClass}
                  />
                </InputField>

                {(kind === "webhook" || kind === "scheduled_report" || kind === "outlook") && (
                  <InputField label={kind === "webhook" ? "Webhook URL (HTTPS)" : "Recipient email address"} error={targetError || serverErrors.target}>
                    <input
                      value={target}
                      onChange={(e) => setTarget(e.target.value)}
                      placeholder={kind === "webhook" ? "https://hooks.company.example/trade" : "exports@company.example"}
                      className={inputClass}
                    />
                  </InputField>
                )}

                {(kind === "scheduled_report" || kind === "outlook") && (
                  <InputField label="Schedule cron (UTC)" error={cronErr || serverErrors.schedule_cron}>
                    <input
                      value={scheduleCron}
                      onChange={(e) => setScheduleCron(e.target.value)}
                      placeholder="0 9 * * 1"
                      className={`${inputClass} num`}
                    />
                  </InputField>
                )}

                <Button
                  variant="primary"
                  className="w-full"
                  loading={createMutation.isPending}
                  disabled={!name.trim() || !!targetError || !!cronErr}
                  onClick={() =>
                    createMutation.mutate({
                      kind,
                      name,
                      target,
                      schedule_cron: scheduleCron,
                      config_json: { hs_code: hsCode, origin: originCountry, currency },
                    })
                  }
                >
                  <PlugZap className="h-3.5 w-3.5" />
                  Create connector
                </Button>

                {revealedSecret && (
                  <div className="rounded-xl border border-[var(--brand)]/40 bg-[var(--brand-soft)] p-3 text-[12px]">
                    <div className="font-semibold text-[var(--brand)]">
                      Copy your API key now (shown once):
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2 rounded bg-[var(--surface)] px-2.5 py-1.5 font-mono text-[11.5px] text-[var(--ink)]">
                      <span className="truncate">{revealedSecret}</span>
                      <button
                        type="button"
                        onClick={() => {
                          void navigator.clipboard?.writeText(revealedSecret);
                          toast({ title: "Copied API key", tone: "success" });
                        }}
                      >
                        <Copy className="h-3.5 w-3.5 text-[var(--brand)]" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </Panel>
          </div>

          {/* Configured Connectors & Live Google Sheets / Outlook Snippets */}
          <div className="lg:col-span-7">
            <Panel
              title="Active connectors & feeds"
              subtitle="Live Google Sheets IMPORTDATA formulas, Outlook .ics calendars, webhooks & API tokens"
            >
              {integrationsQuery.isLoading ? (
                <SkeletonRows rows={4} />
              ) : (integrationsQuery.data?.length ?? 0) === 0 ? (
                <EmptyState
                  icon={<PlugZap className="h-8 w-8" />}
                  title="No integrations configured yet"
                  description="Create an API key, Google Sheets live CSV feed, Outlook schedule, or webhook on the left."
                />
              ) : (
                <div className="space-y-3">
                  {integrationsQuery.data!.map((item) => {
                    const feedToken = item.config_json?.feed_token;
                    const sheetsFormula =
                      item.kind === "google_sheets" && feedToken && typeof window !== "undefined"
                        ? `=IMPORTDATA("${window.location.origin}/api/v1/integrations/feeds/sheets/${feedToken}.csv?hs_code=${hsCode}&origin=${originCountry}")`
                        : null;
                    const outlookIcsUrl =
                      item.kind === "outlook" && feedToken
                        ? `/api/v1/integrations/feeds/outlook/${feedToken}.ics?hs_code=${hsCode}`
                        : null;

                    return (
                      <div
                        key={item.id}
                        className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/45 p-4 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex items-center gap-2">
                            {item.kind === "api_key" && <KeyRound className="h-4 w-4 text-[var(--brand)]" />}
                            {item.kind === "webhook" && <Webhook className="h-4 w-4 text-[var(--brand)]" />}
                            {item.kind === "scheduled_report" && <Mail className="h-4 w-4 text-[var(--brand)]" />}
                            {item.kind === "google_sheets" && <FileSpreadsheet className="h-4 w-4 text-[var(--good)]" />}
                            {item.kind === "outlook" && <Calendar className="h-4 w-4 text-[var(--brand)]" />}
                            <span className="font-semibold text-[var(--ink)]">{item.name}</span>
                            <Badge tone="blue">{item.kind.replace(/_/g, " ")}</Badge>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <Button
                              size="sm"
                              variant="ghost"
                              loading={testMutation.isPending}
                              onClick={() => testMutation.mutate(item.id)}
                            >
                              <Send className="h-3 w-3" />
                              Test
                            </Button>
                            <button
                              type="button"
                              onClick={() => deleteMutation.mutate(item.id)}
                              aria-label={`Delete ${item.name}`}
                              className="rounded-full p-1.5 text-[var(--muted)] hover:bg-[var(--surface)] hover:text-[var(--bad)]"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-3 text-[12px] text-[var(--muted)]">
                          <span>Prefix: {item.secret_prefix}</span>
                          {item.target && <span>Target: {item.target}</span>}
                          {item.schedule_cron && <span className="num">Cron: {item.schedule_cron}</span>}
                          {item.last_triggered_at && (
                            <span>Last tested: {item.last_triggered_at.slice(0, 19)}Z</span>
                          )}
                        </div>

                        {sheetsFormula && (
                          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 py-2 font-mono text-[11px] text-[var(--ink)]">
                            <span className="truncate">{sheetsFormula}</span>
                            <button
                              type="button"
                              onClick={() => {
                                void navigator.clipboard?.writeText(sheetsFormula);
                                toast({ title: "Copied Google Sheets formula", tone: "success" });
                              }}
                              className="shrink-0 font-sans text-[11px] font-semibold text-[var(--brand)]"
                            >
                              Copy formula
                            </button>
                          </div>
                        )}

                        {outlookIcsUrl && (
                          <div>
                            <a
                              href={outlookIcsUrl}
                              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[11.5px] font-medium text-[var(--brand)] hover:border-[var(--brand)]"
                            >
                              <Download className="h-3 w-3" />
                              Download Outlook .ICS digest schedule
                            </a>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </Panel>
          </div>
        </div>

        {/* System Readiness, Cache Telemetry & Background Ingestion Queue */}
        <Panel
          title="Background ingestion queue, Redis cache & data sources"
          subtitle="Queue non-blocking UN Comtrade / WTO refreshes, inspect cache telemetry, and verify registered data sources"
          actions={
            <Button
              size="sm"
              variant="primary"
              loading={enqueueJobMutation.isPending}
              onClick={() => enqueueJobMutation.mutate()}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Enqueue HS {hsCode} ingestion job
            </Button>
          }
        >
          <div className="space-y-5">
            {readinessQuery.data && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                  <div className="flex items-center justify-between text-[11.5px] text-[var(--muted)]">
                    <span>Database engine</span>
                    <Badge tone={readinessQuery.data.database.connected ? "positive" : "risk"}>
                      {readinessQuery.data.database.connected ? "Ready" : "Error"}
                    </Badge>
                  </div>
                  <div className="mt-1 font-serif text-[16px] font-semibold uppercase text-[var(--ink)]">
                    {readinessQuery.data.database.engine}
                  </div>
                </div>

                <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                  <div className="flex items-center justify-between text-[11.5px] text-[var(--muted)]">
                    <span>Response cache</span>
                    <Badge tone={readinessQuery.data.cache.connected ? "positive" : "neutral"}>
                      {readinessQuery.data.cache.backend}
                    </Badge>
                  </div>
                  <div className="num mt-1 font-serif text-[16px] font-semibold text-[var(--ink)]">
                    {readinessQuery.data.cache.hits} hits / {readinessQuery.data.cache.misses} misses
                  </div>
                </div>

                <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                  <div className="flex items-center justify-between text-[11.5px] text-[var(--muted)]">
                    <span>Private Document Vault</span>
                    <Badge tone={readinessQuery.data.storage.writable ? "positive" : "risk"}>
                      {readinessQuery.data.storage.backend}
                    </Badge>
                  </div>
                  <div className="mt-1 font-serif text-[16px] font-semibold text-[var(--ink)]">
                    Signed downloads active
                  </div>
                </div>

                <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                  <div className="flex items-center justify-between text-[11.5px] text-[var(--muted)]">
                    <span>Security / Auth mode</span>
                    <Badge tone="blue">{readinessQuery.data.auth_mode}</Badge>
                  </div>
                  <div className="num mt-1 font-serif text-[16px] font-semibold text-[var(--ink)]">
                    {readinessQuery.data.ingestion_jobs.total} logged jobs
                  </div>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <div className="space-y-2.5">
                <div className="flex items-center gap-1.5 text-[13px] font-semibold text-[var(--ink)]">
                  <Database className="h-4 w-4 text-[var(--brand)]" />
                  Recent background ingestion jobs
                </div>
                {jobsQuery.isLoading ? (
                  <SkeletonRows rows={3} />
                ) : (jobsQuery.data?.items?.length ?? 0) === 0 ? (
                  <div className="rounded-xl border border-dashed border-[var(--line)] p-4 text-[12.5px] text-[var(--muted)]">
                    No background ingestion jobs recorded yet. Click “Enqueue HS {hsCode} ingestion job” to run one.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {jobsQuery.data!.items.slice(0, 8).map((job) => (
                      <div
                        key={job.id}
                        className="flex items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3.5 py-2 text-[12px]"
                      >
                        <div>
                          <div className="font-semibold text-[var(--ink)]">
                            {job.id} · HS {job.hs_code} ({job.origin_iso2} → {job.destination_iso2})
                          </div>
                          <div className="text-[11px] text-[var(--muted)]">
                            Attempts: {job.attempts} · Records ingested: {job.records_ingested}
                          </div>
                        </div>
                        <Badge
                          tone={
                            job.status === "completed"
                              ? "positive"
                              : job.status === "failed"
                              ? "risk"
                              : "warning"
                          }
                        >
                          {job.status}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2.5" data-testid="data-freshness">
                <div className="text-[13px] font-semibold text-[var(--ink)]">Data freshness</div>
                <div className="space-y-2">
                  {(freshnessQuery.data?.items ?? []).map((f) => (
                    <div key={f.source_id} className="flex items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3.5 py-2 text-[12px]">
                      <div className="min-w-0">
                        <div className="truncate font-semibold text-[var(--ink)]">{f.dataset}</div>
                        <div className="text-[11px] text-[var(--muted)]">
                          {f.as_of ? `As of ${f.as_of} (${f.age_days} days old, refresh every ${f.refresh_every_days})` : "Not loaded"}
                          {f.status !== "fresh" ? ` · ${f.reload_with}` : ""}
                        </div>
                      </div>
                      <Badge tone={f.status === "fresh" ? "positive" : "risk"}>{f.status}</Badge>
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2.5">
                <div className="text-[13px] font-semibold text-[var(--ink)]">
                  Authoritative data sources registry
                </div>
                <div className="space-y-2">
                  {(dataSourcesQuery.data ?? []).slice(0, 6).map((ds) => (
                    <div
                      key={ds.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3.5 py-2 text-[12px]"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-semibold text-[var(--ink)]">{ds.name}</div>
                        <div className="text-[11px] text-[var(--muted)]">
                          {ds.source_type} · Retrieved {ds.retrieved_at}
                        </div>
                      </div>
                      <Badge tone={ds.status === "official" ? "positive" : "neutral"}>
                        {ds.status}
                      </Badge>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </Panel>

        {/* Signed Webhook Deliveries & Security Audit Trail */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Panel
            title="Signed webhook deliveries"
            subtitle="HMAC-SHA256 outbound event dispatches & SSRF safety status"
            actions={
              <a
                href="/api/metrics"
                target="_blank"
                rel="noreferrer"
                className="text-[11.5px] font-semibold text-[var(--brand)] hover:underline"
              >
                Open Prometheus /metrics ↗
              </a>
            }
          >
            {(deliveriesQuery.data?.length ?? 0) === 0 ? (
              <div className="text-[12.5px] text-[var(--muted)]">
                No webhook deliveries recorded yet. Test any webhook connector or award an RFQ to emit events.
              </div>
            ) : (
              <div className="space-y-2">
                {deliveriesQuery.data!.slice(0, 8).map((d) => (
                  <div
                    key={d.id}
                    className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/40 px-3.5 py-2.5 text-[12px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--ink)]">{d.event_type}</span>
                      <Badge
                        tone={
                          d.delivery_status === "delivered"
                            ? "positive"
                            : d.delivery_status === "blocked_ssrf" || d.delivery_status === "failed"
                            ? "risk"
                            : "neutral"
                        }
                      >
                        {d.delivery_status}
                      </Badge>
                    </div>
                    <div className="mt-0.5 truncate font-mono text-[10.5px] text-[var(--muted)]">
                      {d.target_url} · sig: {d.signature_header.slice(0, 32)}…
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel
            title="Organization security audit log"
            subtitle="Immutable trail of logins, PO awards, vault uploads & KYB verifications"
          >
            {(auditLogsQuery.data?.length ?? 0) === 0 ? (
              <div className="text-[12.5px] text-[var(--muted)]">No audit events recorded for current tenant yet.</div>
            ) : (
              <div className="space-y-2">
                {auditLogsQuery.data!.slice(0, 8).map((a) => (
                  <div
                    key={a.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3.5 py-2 text-[12px]"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-[var(--ink)]">{a.action}</div>
                      <div className="truncate text-[11px] text-[var(--muted)]">
                        {a.resource_type}: {a.resource_id} · actor {a.actor_user_id}
                      </div>
                    </div>
                    <span className="num shrink-0 text-[11px] text-[var(--muted)]">
                      {a.created_at.slice(11, 19)}Z
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </AppShell>
  );
}
