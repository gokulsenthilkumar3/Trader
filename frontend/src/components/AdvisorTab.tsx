"use client";

import { useState } from "react";
import { Button, Panel, StatusBadge, inputClass } from "@/components/ui";
import { api } from "@/lib/api";
import type { AdvisorQueryResponse } from "@/lib/types";
import { ShieldCheck } from "lucide-react";

interface AdvisorTabProps {
  originCountry: string;
  hsCode: string;
}

const SAMPLE_PROMPTS = [
  "I manufacture industrial electric motors (850152) in India. Which countries offer the best opportunities?",
  "How does EU CBAM affect Indian flat-rolled steel (720851) exports to Germany in 2026?",
  "Which countries have preferential FTA tariffs for Indian leather footwear (640399)?",
];

export function AdvisorTab({ originCountry, hsCode }: AdvisorTabProps) {
  const [question, setQuestion] = useState(SAMPLE_PROMPTS[0]);
  const [resp, setResp] = useState<AdvisorQueryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const handleAsk = async (qText?: string) => {
    const query = (qText ?? question).trim();
    if (!query) return;
    setLoading(true);
    try {
      const data = await api.askAdvisor({
        question: query,
        origin_country: originCountry,
        hs_code: qText ? undefined : hsCode,
      });
      setResp(data);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <Panel
        className="lg:col-span-8"
        title="Trade intelligence research assistant"
        subtitle="Structured retrieval from trade flows, tariff schedules, and opted-in RFQs"
      >
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {SAMPLE_PROMPTS.map((p) => (
              <button
                key={p}
                onClick={() => {
                  setQuestion(p);
                  void handleAsk(p);
                }}
                className="rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] px-3 py-1.5 text-left text-[12px] text-[#1F2933] transition duration-150 hover:border-[#0F766E]/40 hover:bg-white"
              >
                {p}
              </button>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleAsk();
              }}
              placeholder="Ask a structured trade, tariff, CBAM, or market question…"
              className={`${inputClass} w-full`}
            />
            <Button variant="primary" loading={loading} onClick={() => void handleAsk()}>
              Run query
            </Button>
          </div>

          {resp && (
            <div className="space-y-4 rounded-[14px] border border-[#E8E1D6] bg-[#FAF7F2] p-4 text-[13px]">
              <div className="whitespace-pre-line leading-relaxed text-[#1F2933]">
                {resp.answer}
              </div>

              {resp.cited_records.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="tb-table text-left text-[12.5px]">
                    <thead>
                      <tr>
                        <th>Market</th>
                        <th className="text-right">Score</th>
                        <th className="text-right">Eff. duty</th>
                        <th className="text-right">Landed / unit</th>
                        <th className="text-right">Benchmark</th>
                      </tr>
                    </thead>
                    <tbody className="num">
                      {resp.cited_records.map((rec, i) => (
                        <tr key={i}>
                          <td className="font-semibold text-[#1F2933]">
                            {String(rec.country)} ({String(rec.iso2)})
                          </td>
                          <td className="text-right">
                            <StatusBadge tone="blue">{String(rec.overall_score)}/100</StatusBadge>
                          </td>
                          <td className="text-right text-[#1F2933]">
                            {String(rec.effective_duty_pct)}%
                          </td>
                          <td className="text-right text-[#1F2933]">
                            ${String(rec.landed_unit_cost_usd)}
                          </td>
                          <td className="text-right font-medium text-[#0F766E]">
                            ${String(rec.benchmark_unit_value_usd)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex items-center gap-2 border-t border-[#E8E1D6] pt-2.5 text-[12px] text-[#1E7550]">
                <ShieldCheck className="h-4 w-4 shrink-0 text-[#2F9E6E]" />
                <span>{resp.grounding_note}</span>
              </div>
            </div>
          )}
        </div>
      </Panel>

      <Panel
        className="lg:col-span-4"
        title="Pre-export verification sequence"
        subtitle="Standard desk workflow before quoting"
      >
        <ol className="space-y-3 text-[12.5px]">
          <li className="rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-3.5">
            <div className="font-semibold text-[#1F2933]">
              1. Verify HS classification &amp; FTA status
            </div>
            <div className="mt-1 text-[#6B7280]">
              Confirm whether the agreement is In Force (UK CETA, UAE CEPA, ECTA) or Pending
              Ratification (EU FTA, Oman CEPA).
            </div>
          </li>
          <li className="rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-3.5">
            <div className="font-semibold text-[#1F2933]">
              2. Model Incoterms 2020 &amp; CBAM
            </div>
            <div className="mt-1 text-[#6B7280]">
              Compare FOB vs. CIF vs. DDP landed cost with recoverable VAT tracked separately.
            </div>
          </li>
          <li className="rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-3.5">
            <div className="font-semibold text-[#1F2933]">3. KYB &amp; electronic CoO</div>
            <div className="mt-1 text-[#6B7280]">
              Screen counterparty EORI/IEC, lock payment terms (L/C), and issue CoO via DGFT Trade
              Connect.
            </div>
          </li>
        </ol>
      </Panel>
    </div>
  );
}
