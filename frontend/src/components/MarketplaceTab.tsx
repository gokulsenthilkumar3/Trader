"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  CompanyProfile,
  MatchCandidate,
  NegotiationAnalysisResponse,
  RFQItem,
} from "@/lib/types";
import { Building2, Handshake, Lock, ShieldCheck, XCircle } from "lucide-react";

interface MarketplaceTabProps {
  hsCode: string;
}

export function MarketplaceTab({ hsCode }: MarketplaceTabProps) {
  const [companies, setCompanies] = useState<CompanyProfile[]>([]);
  const [rfqs, setRfqs] = useState<RFQItem[]>([]);
  const [selectedRfqId, setSelectedRfqId] = useState<string>("");
  const [matches, setMatches] = useState<MatchCandidate[]>([]);

  // Negotiation Assistant state
  const [sellerQuote, setSellerQuote] = useState(172);
  const [buyerTarget, setBuyerTarget] = useState(154);
  const [sellerFloor, setSellerFloor] = useState(158);
  const [negDest, setNegDest] = useState("GB");
  const [negResult, setNegResult] = useState<NegotiationAnalysisResponse | null>(null);

  useEffect(() => {
    void api.getCompanies().then(setCompanies);
    void api.getRfqs().then((list) => {
      setRfqs(list);
      if (list.length > 0 && !selectedRfqId) {
        setSelectedRfqId(list[0].id);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedRfqId) return;
    void api.getRfqMatches(selectedRfqId).then(setMatches);
  }, [selectedRfqId]);

  const runNegotiation = async () => {
    const res = await api.analyzeNegotiation({
      hs_code: hsCode,
      destination_iso2: negDest,
      seller_quoted_unit_price_usd: sellerQuote,
      buyer_target_unit_price_usd: buyerTarget,
      confidential_seller_floor_usd: sellerFloor,
    });
    setNegResult(res);
  };

  useEffect(() => {
    void runNegotiation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hsCode, negDest]);

  return (
    <div className="space-y-6">
      {/* Top Compliance Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <span>
            <strong>Compliance-First Directory:</strong> All Indian suppliers are opted-in with
            verified IEC/GST/MCA KYB &amp; DPDP Act consent. No Indian Customs Section 135AA shipment
            scraping.
          </span>
        </div>
        <span className="font-mono text-[11px] text-emerald-300">DPDP + S.135AA Safe</span>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Trade Match Engine (RFQs + 7-Factor Weighted Scorer) */}
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Handshake className="h-4 w-4 text-sky-400" />
              Trade Match Engine — Active Buyer RFQs
            </h2>
            <span className="text-[11px] text-slate-400">
              Hard Cert Filters + 7-Factor Weighted Score
            </span>
          </div>

          <div className="grid grid-cols-1 gap-2">
            {rfqs.map((r) => (
              <button
                key={r.id}
                onClick={() => setSelectedRfqId(r.id)}
                className={`rounded-lg border p-3 text-left text-xs transition ${
                  selectedRfqId === r.id
                    ? "border-sky-500/60 bg-sky-500/10"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-100">{r.title}</span>
                  <span className="font-mono text-sky-300">
                    Target ${r.target_unit_price_usd} {r.incoterm}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                  <span>Buyer: {r.buyer_name}</span>
                  <span>Dest: {r.destination_iso2}</span>
                  <span>Qty: {r.quantity.toLocaleString()}</span>
                  <span>Certs: {r.required_certifications.join(", ")}</span>
                </div>
              </button>
            ))}
          </div>

          {/* Match Results */}
          <div className="space-y-2 pt-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Ranked Supplier Matches
            </h3>
            {matches.length === 0 ? (
              <p className="text-xs text-slate-500">No suppliers match this RFQ HS code yet.</p>
            ) : (
              matches.map((m) => (
                <div
                  key={m.supplier_id}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold text-slate-100">{m.supplier_name}</span>
                      <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {m.country_iso2} · {m.verification_status}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {m.passed_hard_filters ? (
                        <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono font-semibold text-emerald-300">
                          Match {m.match_score}/100
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded bg-rose-500/15 px-2 py-0.5 font-medium text-rose-300">
                          <XCircle className="h-3 w-3" /> Filtered ({m.match_score})
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-4 font-mono text-[11px] text-slate-300">
                    <span>FOB/Unit: ${m.estimated_unit_price_usd}</span>
                    <span>Est. Landed: ${m.estimated_landed_cost_usd}</span>
                    <span>Lead Time: {m.lead_time_days}d</span>
                  </div>
                  {m.filter_failures.length > 0 && (
                    <div className="mt-1 text-[11px] text-rose-300">
                      {m.filter_failures.join(" · ")}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* Neutral Negotiation Intelligence Workspace */}
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Lock className="h-4 w-4 text-amber-400" />
              Neutral Negotiation Workspace
            </h2>
            <span className="text-[11px] text-slate-400">HS {hsCode}</span>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="space-y-1">
              <span className="text-slate-400">Seller Quote ($)</span>
              <input
                type="number"
                value={sellerQuote}
                onChange={(e) => setSellerQuote(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Buyer Target ($)</span>
              <input
                type="number"
                value={buyerTarget}
                onChange={(e) => setBuyerTarget(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Confidential Floor ($)</span>
              <input
                type="number"
                value={sellerFloor}
                onChange={(e) => setSellerFloor(Number(e.target.value))}
                className="w-full rounded-lg border border-amber-500/40 bg-slate-950 px-2.5 py-2 font-mono text-amber-200"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Market ISO2</span>
              <input
                type="text"
                maxLength={2}
                value={negDest}
                onChange={(e) => setNegDest(e.target.value.toUpperCase())}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
              />
            </label>
          </div>

          <button
            onClick={() => void runNegotiation()}
            className="w-full rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400"
          >
            Calculate Fair Counteroffer Band
          </button>

          {negResult && (
            <div className="space-y-3 rounded-lg border border-slate-800 bg-slate-950/80 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Suggested Counteroffer</span>
                <span className="font-mono text-xl font-bold text-emerald-400">
                  ${negResult.suggested_counteroffer_usd}
                </span>
              </div>
              <div className="flex justify-between font-mono text-[11px] text-slate-300">
                <span>
                  Market Range: ${negResult.market_benchmark_low_usd} – $
                  {negResult.market_benchmark_high_usd}
                </span>
                <span>Median: ${negResult.market_benchmark_median_usd}</span>
              </div>
              <p className="border-t border-slate-800 pt-2 text-[11px] leading-relaxed text-slate-300">
                {negResult.guidance}
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Verified KYB Companies Directory */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
          <Building2 className="h-4 w-4 text-sky-400" />
          Verified Opted-In Companies ({companies.length})
        </h3>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {companies.map((c) => (
            <div
              key={c.id}
              className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 text-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-slate-100">{c.name}</div>
                <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] uppercase text-sky-300">
                  {c.role}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-slate-400">
                {c.country_iso2} · {c.business_type} · Risk {c.risk_score}/100
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {c.certifications.map((cert) => (
                  <span
                    key={cert}
                    className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300"
                  >
                    {cert}
                  </span>
                ))}
              </div>
              <div className="mt-2 border-t border-slate-800/70 pt-2 font-mono text-[10px] text-slate-500">
                Provenance: {c.data_provenance}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
