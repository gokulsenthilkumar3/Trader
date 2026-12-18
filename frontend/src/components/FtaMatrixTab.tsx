"use client";

import { Panel, StatusBadge } from "@/components/ui";
import type { TariffComparisonItem, TradeAgreementItem } from "@/lib/types";

interface FtaMatrixTabProps {
  hsCode: string;
  tariffs: TariffComparisonItem[];
  agreements: TradeAgreementItem[];
}

export function FtaMatrixTab({ hsCode, tariffs, agreements }: FtaMatrixTabProps) {
  return (
    <div className="space-y-4">
      <Panel
        noPadding
        title="2025–2026 India trade agreements"
        subtitle="Effective agreements vs. signed pacts pending formal ratification"
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] font-semibold uppercase tracking-wide text-[#687887]">
              <tr className="h-10">
                <th className="px-4">Agreement</th>
                <th className="px-4">Partners</th>
                <th className="px-4">Status</th>
                <th className="px-4">Effective / Signed</th>
                <th className="px-4">Scope summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E1E6E8]">
              {agreements.map((ag) => (
                <tr key={ag.id} className="h-12 hover:bg-[#F4F5F3]/70">
                  <td className="px-4 font-medium text-[#263746]">{ag.name}</td>
                  <td className="px-4 tabular-nums text-[#687887]">
                    {ag.partner_iso2_list.join(", ")}
                  </td>
                  <td className="px-4">
                    <StatusBadge tone={ag.status === "in_force" ? "positive" : "warning"}>
                      {ag.status === "in_force" ? "In force" : "Signed · Pending"}
                    </StatusBadge>
                  </td>
                  <td className="px-4 tabular-nums text-[#263746]">{ag.effective_date}</td>
                  <td className="max-w-md px-4 text-[12px] text-[#687887]">{ag.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel
        noPadding
        title={`HS ${hsCode} — Tariff, rules of origin & NTM matrix`}
        subtitle="Spreadsheet comparison of MFN vs. preferential duties, required certificates, TRQs, and EU CBAM exposure"
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] font-semibold uppercase tracking-wide text-[#687887]">
              <tr className="h-10">
                <th className="px-4">Importer</th>
                <th className="px-4 text-right">MFN duty</th>
                <th className="px-4 text-right">FTA duty</th>
                <th className="px-4 text-right">Applied</th>
                <th className="px-4">Agreement &amp; status</th>
                <th className="px-4">Rule of origin &amp; certificates</th>
                <th className="px-4">Quotas, NTMs &amp; CBAM</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E1E6E8]">
              {tariffs.map((t) => (
                <tr key={`${t.exporter_iso2}-${t.importer_iso2}`} className="h-14 hover:bg-[#F4F5F3]/70">
                  <td className="px-4 font-medium text-[#263746]">
                    {t.importer_name}{" "}
                    <span className="text-[11px] font-normal text-[#687887]">
                      {t.importer_iso2}
                    </span>
                  </td>
                  <td className="px-4 text-right tabular-nums text-[#687887]">
                    {t.mfn_duty_pct.toFixed(1)}%
                  </td>
                  <td className="px-4 text-right tabular-nums font-medium text-[#438675]">
                    {t.preferential_duty_pct !== null
                      ? `${t.preferential_duty_pct.toFixed(1)}%`
                      : "—"}
                  </td>
                  <td className="px-4 text-right tabular-nums font-semibold text-[#37688A]">
                    {t.effective_duty_pct.toFixed(1)}%
                  </td>
                  <td className="px-4">
                    <div className="text-[#263746]">{t.agreement_name ?? "No FTA (MFN)"}</div>
                    <div className="text-[11px] text-[#687887]">
                      {t.eligibility_status} · {t.data_status}
                    </div>
                  </td>
                  <td className="max-w-xs px-4 py-2">
                    <div className="text-[12px] text-[#263746]">{t.rule_of_origin}</div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {t.required_certificates.map((c) => (
                        <StatusBadge key={c} tone="neutral">
                          {c}
                        </StatusBadge>
                      ))}
                    </div>
                  </td>
                  <td className="max-w-xs px-4 py-2">
                    {t.cbam_covered && (
                      <div className="mb-1">
                        <StatusBadge tone="risk">EU CBAM 2026+</StatusBadge>
                      </div>
                    )}
                    <div className="text-[11px] font-medium text-[#94662B]">{t.quota_note}</div>
                    <div className="text-[11px] text-[#687887]">
                      {t.ntm_requirements.join(" · ")}
                    </div>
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
