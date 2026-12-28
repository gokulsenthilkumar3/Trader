"use client";

import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  DataColumn,
  DataTable,
  EmptyState,
  Panel,
  SkeletonRows,
} from "@/components/ui";
import { api } from "@/lib/api";
import { formatProvenance, formatShortDate } from "@/lib/format";
import type { TariffComparisonItem } from "@/lib/types";
import { CheckCircle2, FileCheck2, ShieldAlert } from "lucide-react";

const HEATMAP_SCALES: Record<string, { label: string; colors: string[] }> = {
  teal_amber: { label: "Teal → Coral", colors: ["#D9F0EC", "#E8A33D", "#D6564A"] },
  emerald_slate: { label: "Emerald → Slate", colors: ["#2F9E6E", "#CBD5E1", "#334E68"] },
  indigo_gold: { label: "Indigo → Gold", colors: ["#E2E8F0", "#375A9E", "#F0B14D"] },
};

export function FtaMatrixTab() {
  const { hsCode, originCountry, openCountryDrawer } = useWorkspace();
  const [applyFta, setApplyFta] = useState(true);
  const [statusFilter, setStatusFilter] = useState<"all" | "in_force" | "signed_pending" | "mfn">("all");
  const [colorScale, setColorScale] = useState("teal_amber");

  const tariffsQuery = useQuery({
    queryKey: ["tariffs-compare", hsCode, originCountry, applyFta],
    queryFn: () => api.compareTariffs(hsCode, originCountry, applyFta),
  });

  const agreementsQuery = useQuery({
    queryKey: ["agreements"],
    queryFn: api.getAgreements,
  });

  const rows = useMemo(() => tariffsQuery.data ?? [], [tariffsQuery.data]);
  const filteredRows = useMemo(() => {
    if (statusFilter === "all") return rows;
    if (statusFilter === "in_force") return rows.filter((r) => r.agreement_status === "in_force");
    if (statusFilter === "signed_pending") return rows.filter((r) => r.agreement_status === "signed_pending");
    return rows.filter((r) => !r.agreement_id);
  }, [rows, statusFilter]);

  const heatmapOption = useMemo(() => {
    const heatmapRows = rows.slice(0, 14);
    const yLabels = heatmapRows.map((r) => `${r.importer_iso2} · ${r.importer_name}`);
    const xLabels = ["MFN duty %", "Preferential %", "Effective %", "Saving pts"];
    const data: [number, number, number][] = [];
    heatmapRows.forEach((r, rowIdx) => {
      data.push([0, rowIdx, Number(r.mfn_duty_pct.toFixed(1))]);
      data.push([1, rowIdx, Number((r.preferential_duty_pct ?? r.mfn_duty_pct).toFixed(1))]);
      data.push([2, rowIdx, Number(r.effective_duty_pct.toFixed(1))]);
      data.push([3, rowIdx, Number(r.duty_saving_pct_points.toFixed(1))]);
    });
    const maxDuty = Math.max(10, ...data.map((d) => d[2]));
    const palette = HEATMAP_SCALES[colorScale]?.colors ?? HEATMAP_SCALES.teal_amber.colors;

    return {
      tooltip: {
        position: "top",
        formatter: (params: { value: [number, number, number] }) => {
          const [xi, yi, val] = params.value;
          return `${yLabels[yi]}<br/>${xLabels[xi]}: <b>${val.toFixed(1)}%</b>`;
        },
      },
      grid: { left: 150, right: 30, top: 18, bottom: 56 },
      xAxis: { type: "category", data: xLabels, splitArea: { show: true } },
      yAxis: { type: "category", data: yLabels, splitArea: { show: true } },
      visualMap: {
        min: 0,
        max: maxDuty,
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 4,
        inRange: { color: palette },
      },
      series: [
        {
          name: "Tariff Rate %",
          type: "heatmap",
          data: data.map((d) => ({ value: d, iso2: heatmapRows[d[1]]?.importer_iso2 })),
          label: { show: true, fontSize: 11, formatter: (p: { value: [number, number, number] }) => `${p.value[2].toFixed(1)}%` },
        },
      ],
    };
  }, [rows, colorScale]);

  const heatmapCsv = useMemo(
    () =>
      rows.map((r) => ({
        importer_iso2: r.importer_iso2,
        importer_name: r.importer_name,
        mfn_duty_pct: r.mfn_duty_pct,
        preferential_duty_pct: r.preferential_duty_pct ?? r.mfn_duty_pct,
        effective_duty_pct: r.effective_duty_pct,
        saving_pts: r.duty_saving_pct_points,
        agreement: r.agreement_name ?? "MFN",
        status: r.agreement_status ?? "none",
      })),
    [rows]
  );

  const columns: DataColumn<TariffComparisonItem>[] = [
    {
      key: "importer",
      header: "Importing market",
      render: (item) => (
        <div>
          <button
            type="button"
            onClick={() => openCountryDrawer(item.importer_iso2)}
            className="flex items-center gap-2 font-semibold text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
          >
            <span>{item.flag_emoji}</span>
            <span>{item.importer_name}</span>
          </button>
          <div className="text-[11.5px] text-[var(--muted)]">{item.region}</div>
        </div>
      ),
      exportValue: (item) => item.importer_name,
    },
    {
      key: "mfn",
      header: "MFN duty",
      align: "right",
      render: (item) => <span className="num text-[var(--muted)]">{item.mfn_duty_pct.toFixed(1)}%</span>,
      exportValue: (item) => item.mfn_duty_pct,
    },
    {
      key: "pref",
      header: "Pref. duty",
      align: "right",
      render: (item) => (
        <span className="num font-medium text-[var(--ink)]">
          {item.preferential_duty_pct !== null ? `${item.preferential_duty_pct.toFixed(1)}%` : "—"}
        </span>
      ),
      exportValue: (item) => item.preferential_duty_pct ?? item.mfn_duty_pct,
    },
    {
      key: "effective",
      header: "Effective",
      align: "right",
      render: (item) => <span className="num font-semibold text-[var(--brand)]">{item.effective_duty_pct.toFixed(1)}%</span>,
      exportValue: (item) => item.effective_duty_pct,
    },
    {
      key: "saving",
      header: "Advantage",
      align: "right",
      render: (item) =>
        item.duty_saving_pct_points > 0 ? (
          <Badge tone="positive">-{item.duty_saving_pct_points.toFixed(1)} pts</Badge>
        ) : (
          <span className="text-[12px] text-[var(--muted)]">0.0 pts</span>
        ),
      exportValue: (item) => item.duty_saving_pct_points,
    },
    {
      key: "agreement",
      header: "Agreement & status",
      render: (item) => (
        <div className="flex flex-col gap-1">
          <span className="text-[12.5px] font-medium text-[var(--ink)]">
            {item.agreement_name ?? "No bilateral FTA"}
          </span>
          <div className="flex flex-wrap items-center gap-1">
            {item.agreement_status === "in_force" && (
              <Badge tone="positive">
                <CheckCircle2 className="h-3 w-3" /> In force
                {item.effective_from ? ` (${formatShortDate(item.effective_from)})` : ""}
              </Badge>
            )}
            {item.agreement_status === "signed_pending" && (
              <Badge tone="warning">
                <ShieldAlert className="h-3 w-3" /> Signed · Pending
                {item.effective_from ? ` (${formatShortDate(item.effective_from)})` : ""}
              </Badge>
            )}
            {!item.agreement_status && <Badge tone="neutral">MFN</Badge>}
            {item.cbam_covered && <Badge tone="warning">EU CBAM</Badge>}
          </div>
        </div>
      ),
      exportValue: (item) => item.agreement_name ?? "MFN",
    },
    {
      key: "roo",
      header: "Rule of origin & NTMs",
      render: (item) => (
        <div className="max-w-xs text-[12px] text-[var(--muted)]">
          <div>
            <span className="font-medium text-[var(--ink)]">RoO:</span> {item.rule_of_origin}
          </div>
          {item.required_certificates.length > 0 && (
            <div className="mt-0.5 flex items-center gap-1 text-[var(--brand)]">
              <FileCheck2 className="h-3 w-3 shrink-0" />
              <span>{item.required_certificates.join(", ")}</span>
            </div>
          )}
        </div>
      ),
      exportValue: (item) => item.rule_of_origin,
    },
    {
      key: "source",
      header: "Source & vintage",
      render: (item) => (
        <div className="max-w-[220px] text-[11.5px] text-[var(--muted)]">
          {item.source_label ||
            formatProvenance(item.source_label, item.source, item.data_status, item.retrieved_at)}
        </div>
      ),
      exportValue: (item) =>
        item.source_label ||
        formatProvenance(item.source_label, item.source, item.data_status, item.retrieved_at),
    },
  ];

  return (
    <div className="space-y-6">
      {tariffsQuery.isLoading ? (
        <Panel title="Bilateral duty & FTA saving heatmap">
          <SkeletonRows rows={5} />
        </Panel>
      ) : tariffsQuery.isError ? (
        <div className="flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
          <span>Failed to load FTA tariff schedules: {(tariffsQuery.error as Error).message}</span>
          <Button size="sm" onClick={() => void tariffsQuery.refetch()}>
            Retry
          </Button>
        </div>
      ) : rows.length > 0 ? (
        <EChartBox
          title="Bilateral tariff & FTA preference heatmap"
          subtitle={`HS ${hsCode} exported from ${originCountry} — click any cell to inspect destination country`}
          option={heatmapOption}
          height={Math.max(280, Math.min(rows.length, 14) * 32 + 90)}
          csvRows={heatmapCsv}
          fileBaseName={`fta-heatmap-${hsCode}-${originCountry}`}
          headerActions={
            <div className="flex items-center gap-1">
              {Object.entries(HEATMAP_SCALES).map(([k, sc]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setColorScale(k)}
                  className={`rounded-full border px-2 py-0.5 text-[10.5px] font-medium ${
                    colorScale === k
                      ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                      : "border-[var(--line)] text-[var(--muted)]"
                  }`}
                >
                  {sc.label}
                </button>
              ))}
            </div>
          }
          onPointClick={(params) => {
            const p = params as { data?: { iso2?: string } };
            if (p?.data?.iso2) openCountryDrawer(p.data.iso2);
          }}
        />
      ) : null}

      <Panel
        title="Tariff & Rules-of-Origin matrix"
        subtitle={`Comparing bilateral MFN vs preferential rates from ${originCountry} for HS ${hsCode}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: "all", label: "All paths" },
                { id: "in_force", label: "In force" },
                { id: "signed_pending", label: "Signed · Pending" },
                { id: "mfn", label: "MFN baseline" },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setStatusFilter(f.id)}
                className={`rounded-full border px-3 py-1 text-[12px] font-medium transition ${
                  statusFilter === f.id
                    ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                    : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
                }`}
              >
                {f.label}
              </button>
            ))}

            <label className="ml-2 flex items-center gap-1.5 text-[12px] text-[var(--ink)]">
              <input
                type="checkbox"
                checked={applyFta}
                onChange={(e) => setApplyFta(e.target.checked)}
                className="h-4 w-4 accent-[var(--brand)]"
              />
              Apply active FTAs
            </label>
          </div>
        }
      >
        {tariffsQuery.isLoading ? (
          <SkeletonRows rows={6} />
        ) : filteredRows.length === 0 ? (
          <EmptyState
            title="No bilateral tariff schedules matched"
            description={`No explicit schedule matched for HS ${hsCode} under the selected filter.`}
          />
        ) : (
          <DataTable
            data={filteredRows}
            columns={columns}
            rowKey={(item) => item.importer_iso2}
            exportTitle={`FTA Matrix HS ${hsCode} Origin ${originCountry}`}
          />
        )}
      </Panel>

      <Panel
        title="Tracked bilateral & regional agreements"
        subtitle="Official agreement registry with effective dates and partner scopes"
      >
        {agreementsQuery.isLoading ? (
          <SkeletonRows rows={3} />
        ) : (
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
            {(agreementsQuery.data ?? []).map((ag) => (
              <div key={ag.id} className="stat-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="font-serif text-[15px] font-semibold text-[var(--ink)]">{ag.name}</div>
                  <Badge tone={ag.status === "in_force" ? "positive" : "warning"}>
                    {ag.status === "in_force" ? "In force" : "Pending"}
                  </Badge>
                </div>
                <div className="mt-1 text-[11.5px] text-[var(--muted)]">
                  Effective / target: {ag.effective_date}
                </div>
                <p className="mt-2 text-[12.5px] text-[var(--ink)]">{ag.summary}</p>
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {ag.partner_iso2_list.map((iso) => (
                    <button
                      key={iso}
                      type="button"
                      onClick={() => openCountryDrawer(iso)}
                      className="rounded-full border border-[var(--line)] bg-[var(--surface-2)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--brand)] hover:border-[var(--brand)]"
                    >
                      {iso}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
