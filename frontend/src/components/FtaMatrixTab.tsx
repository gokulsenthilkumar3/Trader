"use client";

import type { TariffComparisonItem, TradeAgreementItem } from "@/lib/types";
import { CheckCircle2, Clock, FileCheck2, ShieldAlert } from "lucide-react";

interface FtaMatrixTabProps {
  hsCode: string;
  tariffs: TariffComparisonItem[];
  agreements: TradeAgreementItem[];
}

export function FtaMatrixTab({ hsCode, tariffs, agreements }: FtaMatrixTabProps) {
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <FileCheck2 className="h-4 w-4 text-sky-400" />
              2025–2026 India Free Trade Agreement Status Tracker
            </h2>
            <p className="text-xs text-slate-400">
              Live status distinction between agreements In Force vs Signed &amp; Pending Ratification
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {agreements.map((ag) => (
            <div
              key={ag.id}
              className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-slate-100">{ag.name}</div>
                <span
                  className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                    ag.status === "in_force"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-amber-500/15 text-amber-300"
                  }`}
                >
                  {ag.status === "in_force" ? (
                    <CheckCircle2 className="h-2.5 w-2.5" />
                  ) : (
                    <Clock className="h-2.5 w-2.5" />
                  )}
                  {ag.status === "in_force" ? "In Force" : "Signed / Pending"}
                </span>
              </div>
              <div className="mt-1 font-mono text-[11px] text-sky-400">
                {ag.effective_date} · Partners: {ag.partner_iso2_list.join(", ")}
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-400">{ag.summary}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
        <div className="border-b border-slate-800 px-5 py-3.5">
          <h3 className="text-sm font-semibold text-slate-100">
            HS {hsCode} — Country Tariff, Rules of Origin, Quotas &amp; NTM Compliance Matrix
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Importer</th>
                <th className="px-4 py-3 text-right">MFN Duty</th>
                <th className="px-4 py-3 text-right">FTA Duty</th>
                <th className="px-4 py-3 text-right">Applied Now</th>
                <th className="px-4 py-3">Agreement &amp; Eligibility</th>
                <th className="px-4 py-3">Rule of Origin &amp; Certificates</th>
                <th className="px-4 py-3">Quotas, NTMs &amp; CBAM</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {tariffs.map((t) => (
                <tr key={`${t.exporter_iso2}-${t.importer_iso2}`} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-semibold text-slate-100">
                    {t.importer_name}{" "}
                    <span className="ml-1 text-[10px] font-normal text-slate-400">
                      {t.importer_iso2}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-slate-300">
                    {t.mfn_duty_pct.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-emerald-400">
                    {t.preferential_duty_pct !== null
                      ? `${t.preferential_duty_pct.toFixed(1)}%`
                      : "—"}
                  </td>
                  <td className="px-4 py-3 text-right font-mono font-semibold text-sky-300">
                    {t.effective_duty_pct.toFixed(1)}%
                  </td>
                  <td className="px-4 py-3">
                    <div className="text-slate-200">{t.agreement_name ?? "No FTA (MFN)"}</div>
                    <div className="text-[11px] text-slate-400">{t.eligibility_status}</div>
                    <div className="mt-0.5 font-mono text-[9px] text-amber-300/80">
                      {t.data_status} · {t.retrieved_at}
                    </div>
                  </td>
                  <td className="max-w-xs px-4 py-3">
                    <div className="text-slate-300">{t.rule_of_origin}</div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {t.required_certificates.map((c) => (
                        <span
                          key={c}
                          className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300"
                        >
                          {c}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="max-w-xs px-4 py-3">
                    {t.cbam_covered && (
                      <span className="mb-1 inline-flex items-center gap-1 rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
                        <ShieldAlert className="h-3 w-3" /> EU CBAM 2026+
                      </span>
                    )}
                    <div className="text-[11px] font-medium text-amber-300/90">{t.quota_note}</div>
                    <ul className="mt-0.5 list-inside list-disc text-[11px] text-slate-400">
                      {t.ntm_requirements.map((n) => (
                        <li key={n}>{n}</li>
                      ))}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
