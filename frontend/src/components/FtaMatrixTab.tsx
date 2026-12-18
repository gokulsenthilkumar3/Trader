"use client";

import { Panel, StatusBadge } from "@/components/ui";
import type { TariffComparisonItem, TradeAgreementItem } from "@/lib/types";
import { Info } from "lucide-react";

interface FtaMatrixTabProps {
  hsCode: string;
  tariffs: TariffComparisonItem[];
  agreements: TradeAgreementItem[];
}

export function FtaMatrixTab({ hsCode, tariffs, agreements }: FtaMatrixTabProps) {
  return (
    <div className="space-y-6">
      <Panel
        flat
        noPadding
        title="2025–2026 India trade agreements"
        subtitle="Effective agreements vs. signed pacts awaiting ratification"
      >
        <div className="overflow-x-auto">
          <table className="tb-table text-left text-[13px]">
            <thead>
              <tr>
                <th>Agreement</th>
                <th>Partners</th>
                <th>Status</th>
                <th>Effective / signed</th>
                <th>Scope summary</th>
              </tr>
            </thead>
            <tbody>
              {agreements.map((ag) => (
                <tr key={ag.id} className="rise-row">
                  <td className="font-semibold text-[#1F2933]">{ag.name}</td>
                  <td className="num text-[#6B7280]">{ag.partner_iso2_list.join(", ")}</td>
                  <td>
                    <StatusBadge tone={ag.status === "in_force" ? "positive" : "warning"}>
                      {ag.status === "in_force" ? "In force" : "Signed · Pending"}
                    </StatusBadge>
                  </td>
                  <td className="num text-[#1F2933]">{ag.effective_date}</td>
                  <td className="max-w-md text-[12px] text-[#6B7280]">{ag.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel
        flat
        noPadding
        title={`HS ${hsCode} — Tariff, rules of origin & NTM matrix`}
        subtitle="MFN vs. preferential duties, required certificates, TRQs, and EU CBAM exposure"
      >
        <div className="overflow-x-auto">
          <table className="tb-table text-left text-[13px]">
            <thead>
              <tr>
                <th>Importer</th>
                <th className="text-right">MFN duty</th>
                <th className="text-right">FTA duty</th>
                <th className="text-right">Applied</th>
                <th>Agreement</th>
                <th>Rule of origin &amp; certificates</th>
                <th>Quotas, NTMs &amp; CBAM</th>
                <th className="text-center">Source</th>
              </tr>
            </thead>
            <tbody>
              {tariffs.map((t) => (
                <tr key={`${t.exporter_iso2}-${t.importer_iso2}`} className="rise-row">
                  <td className="font-semibold text-[#1F2933]">
                    {t.importer_name}{" "}
                    <span className="text-[11px] font-normal text-[#6B7280]">
                      {t.importer_iso2}
                    </span>
                  </td>
                  <td className="num text-right text-[#6B7280]">{t.mfn_duty_pct.toFixed(1)}%</td>
                  <td className="num text-right font-medium text-[#2F9E6E]">
                    {t.preferential_duty_pct !== null
                      ? `${t.preferential_duty_pct.toFixed(1)}%`
                      : "—"}
                  </td>
                  <td className="num text-right font-semibold text-[#0F766E]">
                    {t.effective_duty_pct.toFixed(1)}%
                  </td>
                  <td>
                    <div className="text-[#1F2933]">{t.agreement_name ?? "No FTA (MFN)"}</div>
                    <div className="text-[11.5px] text-[#6B7280]">{t.eligibility_status}</div>
                  </td>
                  <td className="max-w-xs">
                    <div className="text-[12px] text-[#1F2933]">{t.rule_of_origin}</div>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {t.required_certificates.map((c) => (
                        <StatusBadge key={c} tone="neutral">
                          {c}
                        </StatusBadge>
                      ))}
                    </div>
                  </td>
                  <td className="max-w-xs">
                    {t.cbam_covered && (
                      <div className="mb-1">
                        <StatusBadge tone="risk">EU CBAM 2026+</StatusBadge>
                      </div>
                    )}
                    <div className="text-[11.5px] font-medium text-[#9A6312]">{t.quota_note}</div>
                    <div className="text-[11.5px] text-[#6B7280]">
                      {t.ntm_requirements.join(" · ")}
                    </div>
                  </td>
                  <td className="text-center">
                    <span
                      title={`${t.data_status} · Source: ${t.source} · Retrieved ${t.retrieved_at}`}
                      className="inline-flex h-7 w-7 cursor-help items-center justify-center rounded-full border border-[#E8A33D]/40 bg-[#E8A33D]/12 text-[#9A6312]"
                    >
                      <Info className="h-3.5 w-3.5" />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
