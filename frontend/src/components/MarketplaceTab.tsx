"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  CompanyProfile,
  IncotermType,
  MatchCandidate,
  NegotiationAnalysisResponse,
  QuotationItem,
  RFQItem,
} from "@/lib/types";
import {
  Building2,
  FilePlus2,
  Handshake,
  Lock,
  PlusCircle,
  ShieldCheck,
  XCircle,
} from "lucide-react";

interface MarketplaceTabProps {
  hsCode: string;
}

export function MarketplaceTab({ hsCode }: MarketplaceTabProps) {
  const [companies, setCompanies] = useState<CompanyProfile[]>([]);
  const [rfqs, setRfqs] = useState<RFQItem[]>([]);
  const [selectedRfqId, setSelectedRfqId] = useState<string>("");
  const [matches, setMatches] = useState<MatchCandidate[]>([]);
  const [quotes, setQuotes] = useState<QuotationItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Create RFQ form
  const [showRfqForm, setShowRfqForm] = useState(false);
  const [rfqTitle, setRfqTitle] = useState("");
  const [rfqDest, setRfqDest] = useState("GB");
  const [rfqQty, setRfqQty] = useState(1000);
  const [rfqTarget, setRfqTarget] = useState(160);

  // Register Company form
  const [showCompForm, setShowCompForm] = useState(false);
  const [compName, setCompName] = useState("");
  const [compIso, setCompIso] = useState("IN");
  const [compRole, setCompRole] = useState<"exporter" | "importer">("exporter");
  const [compIec, setCompIec] = useState("");

  // Submit Quote form
  const [quoteUnit, setQuoteUnit] = useState(165);
  const [quoteFloor, setQuoteFloor] = useState(150);

  // Negotiation Assistant state
  const [sellerQuote, setSellerQuote] = useState(172);
  const [buyerTarget, setBuyerTarget] = useState(154);
  const [sellerFloor, setSellerFloor] = useState(158);
  const [negDest, setNegDest] = useState("GB");
  const [negResult, setNegResult] = useState<NegotiationAnalysisResponse | null>(null);

  const loadAll = async () => {
    const [cList, rList] = await Promise.all([api.getCompanies(), api.getRfqs()]);
    setCompanies(cList);
    setRfqs(rList);
    if (rList.length > 0 && !selectedRfqId) {
      setSelectedRfqId(rList[0].id);
    }
  };

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedRfqId) return;
    void Promise.all([api.getRfqMatches(selectedRfqId), api.getRfqQuotes(selectedRfqId)]).then(
      ([m, q]) => {
        setMatches(m);
        setQuotes(q);
      }
    );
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

  const handleCreateRfq = async (e: React.FormEvent) => {
    e.preventDefault();
    const buyer = companies.find((c) => c.role === "importer") ?? companies[0];
    if (!buyer || !rfqTitle.trim()) return;
    const created = await api.createRfq({
      buyer_company_id: buyer.id,
      hs_code: hsCode,
      title: rfqTitle.trim(),
      destination_iso2: rfqDest,
      quantity: rfqQty,
      target_unit_price_usd: rfqTarget,
      incoterm: "CIF",
      required_certifications: ["ISO 9001"],
    });
    setRfqTitle("");
    setShowRfqForm(false);
    await loadAll();
    setSelectedRfqId(created.id);
    setStatusMsg(`Created RFQ ${created.id}: ${created.title}`);
  };

  const handleRegisterCompany = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!compName.trim()) return;
    const created = await api.registerCompany({
      name: compName.trim(),
      country_iso2: compIso,
      role: compRole,
      business_type: compRole === "exporter" ? "Manufacturer" : "Importer & Distributor",
      hs_codes: [hsCode],
      certifications: ["ISO 9001", "CE"],
      iec_or_reg_id: compIec.trim(),
      gstin_or_tax_id: "",
      dpdp_consent_verified: true,
    });
    setCompName("");
    setCompIec("");
    setShowCompForm(false);
    await loadAll();
    setStatusMsg(`Registered ${created.name} (${created.verification_status})`);
  };

  const handleSubmitQuote = async () => {
    if (!selectedRfqId) return;
    const supplier = companies.find((c) => c.role === "exporter") ?? companies[0];
    if (!supplier) return;
    await api.submitQuote({
      rfq_id: selectedRfqId,
      supplier_company_id: supplier.id,
      quoted_unit_price_usd: quoteUnit,
      confidential_floor_price_usd: quoteFloor,
      incoterm: "CIF",
      lead_time_days: 24,
      notes: "Submitted via TradeBridge Buyer–Seller Workspace",
    });
    const q = await api.getRfqQuotes(selectedRfqId);
    setQuotes(q);
    setStatusMsg(`Submitted quotation ($${quoteUnit}/unit CIF) for RFQ ${selectedRfqId}`);
  };

  const handleIssueOrder = async (match: MatchCandidate) => {
    const activeRfq = rfqs.find((r) => r.id === selectedRfqId);
    if (!activeRfq) return;
    const po = await api.createOrder({
      rfq_id: activeRfq.id,
      buyer_company_id: activeRfq.buyer_company_id,
      supplier_company_id: match.supplier_id,
      hs_code: activeRfq.hs_code,
      destination_iso2: activeRfq.destination_iso2,
      quantity: activeRfq.quantity,
      agreed_unit_price_usd: match.estimated_landed_cost_usd,
      incoterm: activeRfq.incoterm as IncotermType,
      payment_terms: "30% Advance / 70% Irrevocable L/C at Sight",
    });
    setStatusMsg(
      `Purchase Order ${po.id} issued ($${po.total_contract_value_usd.toLocaleString()}) — check Trade Execution in AI Advisor & Execution tab.`
    );
  };

  return (
    <div className="space-y-6">
      {/* Compliance & Status Banner */}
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

      {statusMsg && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Trade Match Engine (RFQs + Quotes + 7-Factor Weighted Scorer) */}
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Handshake className="h-4 w-4 text-sky-400" />
              Trade Match Engine — Active Buyer RFQs
            </h2>
            <button
              onClick={() => setShowRfqForm((v) => !v)}
              className="inline-flex items-center gap-1 rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20"
            >
              <FilePlus2 className="h-3.5 w-3.5" />
              New RFQ
            </button>
          </div>

          {showRfqForm && (
            <form
              onSubmit={(e) => void handleCreateRfq(e)}
              className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
            >
              <input
                required
                placeholder="RFQ title (e.g. 1,500 IE3 Motors)"
                value={rfqTitle}
                onChange={(e) => setRfqTitle(e.target.value)}
                className="col-span-2 rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
              />
              <input
                placeholder="Dest ISO2 (GB)"
                maxLength={2}
                value={rfqDest}
                onChange={(e) => setRfqDest(e.target.value.toUpperCase())}
                className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-100"
              />
              <input
                type="number"
                placeholder="Quantity"
                value={rfqQty}
                onChange={(e) => setRfqQty(Number(e.target.value))}
                className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-100"
              />
              <input
                type="number"
                placeholder="Target Price ($)"
                value={rfqTarget}
                onChange={(e) => setRfqTarget(Number(e.target.value))}
                className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-100"
              />
              <button
                type="submit"
                className="rounded bg-sky-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-sky-400"
              >
                Publish RFQ
              </button>
            </form>
          )}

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
                  <span>HS {r.hs_code}</span>
                  <span>Qty: {r.quantity.toLocaleString()}</span>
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
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-slate-100">{m.supplier_name}</span>
                      <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {m.country_iso2} · {m.verification_status}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {m.passed_hard_filters ? (
                        <>
                          <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono font-semibold text-emerald-300">
                            Match {m.match_score}/100
                          </span>
                          <button
                            onClick={() => void handleIssueOrder(m)}
                            className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                          >
                            Issue PO
                          </button>
                        </>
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

          {/* Submit & View Quotations */}
          <div className="space-y-2 border-t border-slate-800 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-slate-200">
                Submitted Quotations ({quotes.length})
              </span>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  value={quoteUnit}
                  onChange={(e) => setQuoteUnit(Number(e.target.value))}
                  aria-label="Quote Price USD"
                  className="w-20 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100"
                />
                <input
                  type="number"
                  value={quoteFloor}
                  onChange={(e) => setQuoteFloor(Number(e.target.value))}
                  aria-label="Confidential Floor USD"
                  title="Confidential floor price (never shown to buyers)"
                  className="w-20 rounded border border-amber-500/40 bg-slate-950 px-2 py-1 font-mono text-xs text-amber-200"
                />
                <button
                  onClick={() => void handleSubmitQuote()}
                  className="rounded bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:bg-slate-700"
                >
                  Submit Quote
                </button>
              </div>
            </div>
            {quotes.map((q) => (
              <div
                key={q.id}
                className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/50 px-3 py-2 text-[11px]"
              >
                <span className="text-slate-200">
                  {q.supplier_name} · <span className="text-slate-400">{q.notes}</span>
                </span>
                <span className="font-mono font-semibold text-emerald-300">
                  ${q.quoted_unit_price_usd} {q.incoterm} ({q.lead_time_days}d)
                </span>
              </div>
            ))}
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

      {/* Verified KYB Companies Directory (Screen 4 full buyer/supplier profile) */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Building2 className="h-4 w-4 text-sky-400" />
            Verified Buyer &amp; Supplier Profiles ({companies.length})
          </h3>
          <button
            onClick={() => setShowCompForm((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20"
          >
            <PlusCircle className="h-3.5 w-3.5" />
            Register Business (KYB)
          </button>
        </div>

        {showCompForm && (
          <form
            onSubmit={(e) => void handleRegisterCompany(e)}
            className="mb-4 grid grid-cols-1 gap-2 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs md:grid-cols-5"
          >
            <input
              required
              placeholder="Legal Company Name"
              value={compName}
              onChange={(e) => setCompName(e.target.value)}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100 md:col-span-2"
            />
            <input
              maxLength={2}
              placeholder="ISO2 (IN)"
              value={compIso}
              onChange={(e) => setCompIso(e.target.value.toUpperCase())}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-100"
            />
            <select
              value={compRole}
              onChange={(e) => setCompRole(e.target.value as "exporter" | "importer")}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            >
              <option value="exporter">Exporter</option>
              <option value="importer">Importer</option>
            </select>
            <div className="flex gap-2">
              <input
                placeholder="IEC / Reg ID"
                value={compIec}
                onChange={(e) => setCompIec(e.target.value)}
                className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-100"
              />
              <button
                type="submit"
                className="shrink-0 rounded bg-sky-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-sky-400"
              >
                Save
              </button>
            </div>
          </form>
        )}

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
                {c.country_iso2} · {c.business_type} · Risk {c.risk_score}/100 · Sanctions:{" "}
                <span className="text-emerald-400">{c.sanctions_status}</span>
              </div>
              <div className="mt-1.5 text-[11px] text-slate-300">
                {c.estimated_annual_demand_usd > 0
                  ? `Est. Demand: $${(c.estimated_annual_demand_usd / 1e6).toFixed(2)}M/yr`
                  : `Capacity: ${c.annual_capacity_units.toLocaleString()} units/yr`}
                {" · "}Contact: <span className="text-sky-300">{c.purchasing_contact}</span>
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
              <div className="mt-2 flex items-center justify-between border-t border-slate-800/70 pt-2 font-mono text-[10px] text-slate-500">
                <span>
                  {c.verification_status} · {c.last_updated}
                </span>
                {c.verification_status !== "verified_kyb" && (
                  <button
                    onClick={() => void api.verifyCompany(c.id).then(() => loadAll())}
                    className="text-sky-400 hover:underline"
                  >
                    Verify KYB
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
