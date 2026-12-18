"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  AdvisorQueryResponse,
  FreightQuoteResponse,
  RiskAssessResponse,
  TradeOrderItem,
} from "@/lib/types";
import { Bot, CheckSquare, Send, ShieldAlert, ShieldCheck, Ship } from "lucide-react";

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

  const [orders, setOrders] = useState<TradeOrderItem[]>([]);
  const [freight, setFreight] = useState<FreightQuoteResponse | null>(null);
  const [freightDest, setFreightDest] = useState("GB");
  const [freightMode, setFreightMode] = useState<"SEA_FCL" | "SEA_LCL" | "AIR">("SEA_FCL");
  const [risk, setRisk] = useState<RiskAssessResponse | null>(null);

  useEffect(() => {
    void api.listOrders().then(setOrders);
    void api
      .estimateFreight({
        origin_country: originCountry,
        destination_country: freightDest,
        total_weight_kg: 18000,
        mode: freightMode,
      })
      .then(setFreight);
    void api
      .assessRisk({
        company_id: "comp_gb_midlands_eng",
        destination_country: freightDest,
        transaction_value_usd: 150000,
        payment_method: "LC",
      })
      .then(setRisk);
  }, [originCountry, freightDest, freightMode]);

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
    <div className="space-y-6">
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
              <div className="whitespace-pre-line leading-relaxed text-slate-200">
                {resp.answer}
              </div>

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
                          Score: {String(rec.overall_score)}/100 · Duty:{" "}
                          {String(rec.effective_duty_pct)}%
                        </div>
                        <div className="font-mono text-slate-400">
                          Landed: ${String(rec.landed_unit_cost_usd)} vs $
                          {String(rec.benchmark_unit_value_usd)}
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

        {/* Live Freight & Risk Assessment Panel */}
        <div className="space-y-4 lg:col-span-4">
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-5 text-xs">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
              <span className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Ship className="h-4 w-4 text-sky-400" />
                Indicative Freight Quote
              </span>
              <div className="flex gap-1.5">
                <input
                  maxLength={2}
                  value={freightDest}
                  onChange={(e) => setFreightDest(e.target.value.toUpperCase())}
                  className="w-10 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-center font-mono text-slate-100"
                />
                <select
                  value={freightMode}
                  onChange={(e) =>
                    setFreightMode(e.target.value as "SEA_FCL" | "SEA_LCL" | "AIR")
                  }
                  className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-100"
                >
                  <option value="SEA_FCL">Sea FCL</option>
                  <option value="SEA_LCL">Sea LCL</option>
                  <option value="AIR">Air</option>
                </select>
              </div>
            </div>
            {freight && (
              <div className="space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-slate-400">18,000 kg Benchmark</span>
                  <span className="font-mono text-base font-bold text-sky-300">
                    ${freight.estimated_freight_usd.toLocaleString()}
                  </span>
                </div>
                <div className="text-[11px] text-slate-300">
                  Transit: {freight.estimated_transit_time} · Valid until {freight.valid_until_utc}
                </div>
                <div className="text-[10px] text-slate-500">{freight.source}</div>
              </div>
            )}
          </div>

          <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/70 p-5 text-xs">
            <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              <span className="text-sm font-semibold text-slate-100">
                Transaction Risk Screening
              </span>
            </div>
            {risk && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Composite Risk ({freightDest} · L/C)</span>
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono font-semibold uppercase text-emerald-300">
                    {risk.composite_risk_score}/100 ({risk.risk_band})
                  </span>
                </div>
                <p className="text-[11px] text-slate-300">{risk.recommendation}</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Live Purchase Orders & Documentation Workflow (Module 06) */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
          <CheckSquare className="h-4 w-4 text-sky-400" />
          Trade Execution — Active Purchase Orders &amp; Documentation ({orders.length})
        </h3>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {orders.map((o) => (
            <div
              key={o.id}
              className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-sky-300">{o.id}</span>
                <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-[10px] uppercase text-indigo-300">
                  {o.status}
                </span>
              </div>
              <div className="mt-1 font-semibold text-slate-100">
                {o.supplier_name} → {o.buyer_name} ({o.destination_iso2})
              </div>
              <div className="mt-1 font-mono text-[11px] text-slate-300">
                HS {o.hs_code} · {o.quantity.toLocaleString()} units @ ${o.agreed_unit_price_usd}{" "}
                {o.incoterm} ={" "}
                <span className="text-emerald-300">
                  ${o.total_contract_value_usd.toLocaleString()}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-slate-400">Payment: {o.payment_terms}</div>
              <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-800 pt-2">
                {Object.entries(o.documents_checklist).map(([doc, st]) => (
                  <span
                    key={doc}
                    className={`rounded px-1.5 py-0.5 text-[10px] ${
                      st === "ready"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : st.includes("submitted")
                        ? "bg-sky-500/15 text-sky-300"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {doc}: {st}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
