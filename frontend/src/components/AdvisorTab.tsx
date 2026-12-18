"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { AdvisorQueryResponse } from "@/lib/types";
import { Bot, CheckSquare, Send, ShieldCheck } from "lucide-react";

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
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Grounded AI Trade Advisor */}
      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-8">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Bot className="h-4 w-4 text-sky-400" />
            Grounded AI Trade Advisor
          </h2>
          <span className="text-[11px] text-emerald-300">
            Retrieves live structured records — never invents buyers or tariffs
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              onClick={() => {
                setQuestion(p);
                void handleAsk(p);
              }}
              className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 text-left text-[11px] text-slate-300 transition hover:border-sky-500/40 hover:text-sky-200"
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
            placeholder="Ask about target markets, tariffs, CBAM, or active buyer RFQs..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
          />
          <button
            onClick={() => void handleAsk()}
            disabled={loading}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {loading ? "Analyzing..." : "Ask"}
          </button>
        </div>

        {resp && (
          <div className="space-y-4 rounded-lg border border-slate-800 bg-slate-950/80 p-4 text-xs">
            <div className="whitespace-pre-line leading-relaxed text-slate-200">{resp.answer}</div>

            {resp.cited_records.length > 0 && (
              <div className="border-t border-slate-800 pt-3">
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Cited Market Records
                </div>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  {resp.cited_records.map((rec, i) => (
                    <div
                      key={i}
                      className="rounded border border-slate-800 bg-slate-900/70 p-2.5 text-[11px]"
                    >
                      <div className="font-semibold text-sky-300">
                        {String(rec.country)} ({String(rec.iso2)})
                      </div>
                      <div className="mt-1 font-mono text-slate-300">
                        Score: {String(rec.overall_score)}/100 · Duty: {String(rec.effective_duty_pct)}%
                      </div>
                      <div className="font-mono text-slate-400">
                        Landed: ${String(rec.landed_unit_cost_usd)} vs ${String(rec.benchmark_unit_value_usd)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex items-center gap-2 border-t border-slate-800 pt-2 text-[11px] text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
              <span>{resp.grounding_note}</span>
            </div>
          </div>
        )}
      </div>

      {/* Trade Execution & Pre-Shipment Checklist */}
      <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-4">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
          <CheckSquare className="h-4 w-4 text-sky-400" />
          <h3 className="text-sm font-semibold text-slate-100">
            Trade Execution Workflow
          </h3>
        </div>
        <p className="text-xs text-slate-400">
          Operational readiness pipeline connecting intelligence to customs &amp; logistics execution:
        </p>
        <ol className="space-y-2 text-xs text-slate-300">
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <strong className="text-slate-100">1. KYB &amp; Sanctions Screening</strong>
            <div className="text-[11px] text-slate-400">
              DGFT IEC + GSTIN + MCA V3 check; buyer EORI/sanctions validation.
            </div>
          </li>
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <strong className="text-slate-100">2. Electronic Certificate of Origin</strong>
            <div className="text-[11px] text-slate-400">
              Submit preferential CoO via DGFT Trade Connect Open API to unlock 0% UK CETA / UAE CEPA / ECTA duties.
            </div>
          </li>
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <strong className="text-slate-100">3. Freight &amp; Marine Insurance</strong>
            <div className="text-[11px] text-slate-400">
              Compare live FCL/LCL quotes (Freightos FBX / SeaRates) with explicit quote validity timestamps.
            </div>
          </li>
          <li className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
            <strong className="text-slate-100">4. Customs &amp; CBAM MRV Pack</strong>
            <div className="text-[11px] text-slate-400">
              ICEGATE Shipping Bill, Commercial Invoice, Packing List, and verified CBAM emissions JSON/XML.
            </div>
          </li>
        </ol>
      </div>
    </div>
  );
}
