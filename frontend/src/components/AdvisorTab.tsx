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
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <Panel
        className="lg:col-span-8"
        title="Trade intelligence research assistant"
        subtitle="Structured retrieval from trade flows, tariff schedules, and opted-in RFQs — no fabricated figures"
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
                className="rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] px-3 py-1.5 text-left text-[12px] text-[#263746] transition duration-150 hover:border-[#37688A]/40 hover:bg-white"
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
              placeholder="Ask a structured trade, tariff, CBAM, or market question..."
              className={inputClass}
            />
            <Button variant="primary" loading={loading} onClick={() => void handleAsk()}>
              Run query
            </Button>
          </div>

          {resp && (
            <div className="space-y-4 rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] p-4 text-[13px]">
              <div className="whitespace-pre-line leading-relaxed text-[#263746]">
                {resp.answer}
              </div>

              {resp.cited_records.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-[#E1E6E8] bg-white">
                  <table className="w-full border-collapse text-left text-[12px]">
                    <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] uppercase text-[#687887]">
                      <tr className="h-9">
                        <th className="px-3">Market</th>
                        <th className="px-3 text-right">Score</th>
                        <th className="px-3 text-right">Eff. duty</th>
                        <th className="px-3 text-right">Landed / unit</th>
                        <th className="px-3 text-right">Benchmark</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E1E6E8] tabular-nums">
                      {resp.cited_records.map((rec, i) => (
                        <tr key={i} className="h-10">
                          <td className="px-3 font-medium text-[#263746]">
                            {String(rec.country)} ({String(rec.iso2)})
                          </td>
                          <td className="px-3 text-right">
                            <StatusBadge tone="blue">{String(rec.overall_score)}/100</StatusBadge>
                          </td>
                          <td className="px-3 text-right text-[#263746]">
                            {String(rec.effective_duty_pct)}%
                          </td>
                          <td className="px-3 text-right text-[#263746]">
                            ${String(rec.landed_unit_cost_usd)}
                          </td>
                          <td className="px-3 text-right text-[#37688A]">
                            ${String(rec.benchmark_unit_value_usd)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex items-center gap-2 border-t border-[#E1E6E8] pt-2 text-[12px] text-[#356C5E]">
                <ShieldCheck className="h-4 w-4 shrink-0 text-[#438675]" />
                <span>{resp.grounding_note}</span>
              </div>
            </div>
          )}
        </div>
      </Panel>

      <Panel
        className="lg:col-span-4"
        title="Recommended workflow"
        subtitle="Standard pre-export verification sequence"
      >
        <ol className="space-y-2.5 text-[12px]">
          <li className="rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] p-3">
            <div className="font-semibold text-[#263746]">1. Verify HS classification &amp; FTA status</div>
            <div className="mt-0.5 text-[#687887]">
              Confirm whether the agreement is In Force (UK CETA, UAE CEPA, ECTA) or Pending
              Ratification (EU FTA, Oman CEPA).
            </div>
          </li>
          <li className="rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] p-3">
            <div className="font-semibold text-[#263746]">2. Model Incoterms 2020 &amp; CBAM</div>
            <div className="mt-0.5 text-[#687887]">
              Compare FOB vs. CIF vs. DDP landed cost with recoverable VAT tracked separately.
            </div>
          </li>
          <li className="rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] p-3">
            <div className="font-semibold text-[#263746]">3. KYB &amp; Electronic CoO</div>
            <div className="mt-0.5 text-[#687887]">
              Screen counterparty EORI/IEC, lock payment terms (L/C), and issue CoO via DGFT Trade
              Connect.
            </div>
          </li>
        </ol>
      </Panel>
    </div>
  );
}
