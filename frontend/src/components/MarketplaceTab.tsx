"use client";

import { useEffect, useState } from "react";
import { Button, InputField, Panel, StatusBadge, inputClass } from "@/components/ui";
import { api } from "@/lib/api";
import type {
  CompanyProfile,
  IncotermType,
  MatchCandidate,
  NegotiationAnalysisResponse,
  QuotationItem,
  RFQItem,
} from "@/lib/types";
import { ShieldCheck } from "lucide-react";

interface MarketplaceTabProps {
  hsCode: string;
}

export function MarketplaceTab({ hsCode }: MarketplaceTabProps) {
  const [companies, setCompanies] = useState<CompanyProfile[]>([]);
  const [rfqs, setRfqs] = useState<RFQItem[]>([]);
  const [selectedRfqId, setSelectedRfqId] = useState<string>("");
  const [matches, setMatches] = useState<MatchCandidate[]>([]);
  const [quotes, setQuotes] = useState<QuotationItem[]>([]);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [showRfqForm, setShowRfqForm] = useState(false);
  const [rfqTitle, setRfqTitle] = useState("");
  const [rfqDest, setRfqDest] = useState("GB");
  const [rfqQty, setRfqQty] = useState(1000);
  const [rfqTarget, setRfqTarget] = useState(160);

  const [showCompForm, setShowCompForm] = useState(false);
  const [compName, setCompName] = useState("");
  const [compIso, setCompIso] = useState("IN");
  const [compRole, setCompRole] = useState<"exporter" | "importer">("exporter");
  const [compIec, setCompIec] = useState("");

  const [quoteUnit, setQuoteUnit] = useState(165);
  const [quoteFloor, setQuoteFloor] = useState(150);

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
    setQuoteError(null);
    void api.getRfqMatches(selectedRfqId).then(setMatches);
    void api
      .getRfqQuotes(selectedRfqId)
      .then(setQuotes)
      .catch((err: unknown) => {
        setQuotes([]);
        setQuoteError(err instanceof Error ? err.message : "Restricted quotation access");
      });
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
    setStatusMsg(null);
    const buyer = companies.find((c) => c.role === "importer") ?? companies[0];
    if (!buyer || !rfqTitle.trim()) return;
    try {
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
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to create RFQ");
    }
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
    try {
      await api.submitQuote({
        rfq_id: selectedRfqId,
        supplier_company_id: supplier.id,
        quoted_unit_price_usd: quoteUnit,
        confidential_floor_price_usd: quoteFloor,
        incoterm: "CIF",
        lead_time_days: 24,
        notes: "Submitted via TradeBridge Marketplace",
      });
      const q = await api.getRfqQuotes(selectedRfqId);
      setQuotes(q);
      setStatusMsg(`Submitted quotation ($${quoteUnit}/unit CIF) for RFQ ${selectedRfqId}`);
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to submit quotation");
    }
  };

  const handleIssueOrder = async (match: MatchCandidate) => {
    const activeRfq = rfqs.find((r) => r.id === selectedRfqId);
    if (!activeRfq) return;
    try {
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
      setStatusMsg(`Purchase order ${po.id} issued ($${po.total_contract_value_usd.toLocaleString()}).`);
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to issue PO (check active org)");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[14px] border border-[#2F9E6E]/25 bg-[#D9F0EC]/50 px-4 py-3 text-[12.5px] text-[#1F2933]">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[#0F766E]" />
          <span>
            <strong>Opt-in compliance directory:</strong> Verified KYB &amp; DPDP Act consent. No
            Indian Customs Section 135AA scraping; tenant isolation enforced per organization.
          </span>
        </div>
        <StatusBadge tone="blue">DPDP + S.135AA safe</StatusBadge>
      </div>

      {statusMsg && (
        <div className="rounded-[12px] border border-[#0F766E]/25 bg-[#D9F0EC]/50 px-4 py-2.5 text-[12.5px] text-[#0F766E]">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Panel
          className="lg:col-span-7"
          title="RFQs & weighted supplier matching"
          subtitle="Hard certification filters + 7-factor weighted ranking"
          actions={
            <Button variant="primary" size="sm" onClick={() => setShowRfqForm((v) => !v)}>
              {showRfqForm ? "Cancel" : "Create RFQ"}
            </Button>
          }
        >
          <div className="space-y-4">
            {showRfqForm && (
              <form
                onSubmit={(e) => void handleCreateRfq(e)}
                className="grid grid-cols-2 gap-3 rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-3.5"
              >
                <div className="col-span-2">
                  <InputField label="RFQ title">
                    <input
                      required
                      placeholder="e.g. 1,500 units IE3 Multi-Phase Motors"
                      value={rfqTitle}
                      onChange={(e) => setRfqTitle(e.target.value)}
                      className={inputClass}
                    />
                  </InputField>
                </div>
                <InputField label="Destination ISO2">
                  <input
                    maxLength={2}
                    value={rfqDest}
                    onChange={(e) => setRfqDest(e.target.value.toUpperCase())}
                    className={inputClass}
                  />
                </InputField>
                <InputField label="Quantity">
                  <input
                    type="number"
                    value={rfqQty}
                    onChange={(e) => setRfqQty(Number(e.target.value))}
                    className={`${inputClass} num`}
                  />
                </InputField>
                <InputField label="Target unit price ($)">
                  <input
                    type="number"
                    value={rfqTarget}
                    onChange={(e) => setRfqTarget(Number(e.target.value))}
                    className={`${inputClass} num`}
                  />
                </InputField>
                <div className="flex items-end">
                  <Button type="submit" variant="primary" className="w-full">
                    Publish RFQ
                  </Button>
                </div>
              </form>
            )}

            <div className="space-y-2">
              {rfqs.map((r) => {
                const selected = selectedRfqId === r.id;
                return (
                  <button
                    key={r.id}
                    onClick={() => setSelectedRfqId(r.id)}
                    className={`flex w-full items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left transition duration-150 ${
                      selected
                        ? "border-[#0F766E]/40 bg-[#D9F0EC]/45"
                        : "border-[#E8E1D6] bg-[#FAF7F2]/60 hover:bg-[#FAF7F2]"
                    }`}
                  >
                    <div>
                      <div className="text-[13px] font-semibold text-[#1F2933]">{r.title}</div>
                      <div className="text-[12px] text-[#6B7280]">
                        {r.buyer_name} · {r.destination_iso2} · HS {r.hs_code} ·{" "}
                        {r.quantity.toLocaleString()} units
                      </div>
                    </div>
                    <div className="text-right num">
                      <div className="text-[13px] font-semibold text-[#0F766E]">
                        ${r.target_unit_price_usd} {r.incoterm}
                      </div>
                      <div className="text-[11.5px] text-[#6B7280]">{r.delivery_window_days}d</div>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="overflow-x-auto">
              <table className="tb-table text-left text-[12.5px]">
                <thead>
                  <tr>
                    <th>Matched supplier</th>
                    <th className="text-right">FOB/unit</th>
                    <th className="text-right">Est. landed</th>
                    <th className="text-right">Lead</th>
                    <th className="text-right">Match</th>
                    <th className="text-right">Order</th>
                  </tr>
                </thead>
                <tbody>
                  {matches.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-[#6B7280]">
                        No suppliers match this RFQ HS code.
                      </td>
                    </tr>
                  ) : (
                    matches.map((m) => (
                      <tr key={m.supplier_id}>
                        <td>
                          <div className="font-semibold text-[#1F2933]">
                            {m.supplier_name}{" "}
                            <span className="text-[11px] font-normal text-[#6B7280]">
                              ({m.country_iso2})
                            </span>
                          </div>
                          {m.filter_failures.length > 0 && (
                            <div className="text-[11px] text-[#D6564A]">
                              {m.filter_failures.join(" · ")}
                            </div>
                          )}
                        </td>
                        <td className="num text-right text-[#1F2933]">
                          ${m.estimated_unit_price_usd}
                        </td>
                        <td className="num text-right font-medium text-[#0F766E]">
                          ${m.estimated_landed_cost_usd}
                        </td>
                        <td className="num text-right text-[#6B7280]">{m.lead_time_days}d</td>
                        <td className="text-right">
                          <StatusBadge tone={m.passed_hard_filters ? "positive" : "risk"}>
                            {m.passed_hard_filters ? `${m.match_score}/100` : `Filtered (${m.match_score})`}
                          </StatusBadge>
                        </td>
                        <td className="text-right">
                          {m.passed_hard_filters && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => void handleIssueOrder(m)}
                            >
                              Issue PO
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="space-y-2 border-t border-[#E8E1D6] pt-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12.5px] font-semibold text-[#1F2933]">
                  Submitted quotations ({quotes.length})
                </span>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    value={quoteUnit}
                    onChange={(e) => setQuoteUnit(Number(e.target.value))}
                    aria-label="Quote Unit Price"
                    className="field num w-20 !py-1.5"
                  />
                  <input
                    type="number"
                    value={quoteFloor}
                    onChange={(e) => setQuoteFloor(Number(e.target.value))}
                    aria-label="Confidential Floor"
                    title="Confidential floor (never returned to buyer API responses)"
                    className="field num w-20 !border-[#E8A33D]/50 !py-1.5"
                  />
                  <Button size="sm" variant="primary" onClick={() => void handleSubmitQuote()}>
                    Submit quote
                  </Button>
                </div>
              </div>
              {quoteError ? (
                <div className="rounded-xl border border-[#D6564A]/30 bg-[#D6564A]/10 px-3 py-2 text-[12px] text-[#A8382E]">
                  {quoteError}
                </div>
              ) : (
                quotes.map((q) => (
                  <div
                    key={q.id}
                    className="flex items-center justify-between rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] px-3.5 py-2 text-[12.5px]"
                  >
                    <span className="text-[#1F2933]">
                      <strong>{q.supplier_name}</strong> ·{" "}
                      <span className="text-[#6B7280]">{q.notes}</span>
                    </span>
                    <span className="num font-semibold text-[#2F9E6E]">
                      ${q.quoted_unit_price_usd} {q.incoterm} ({q.lead_time_days}d)
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </Panel>

        <Panel
          className="lg:col-span-5"
          title="Negotiation intelligence"
          subtitle={`Market-anchored counteroffer for HS ${hsCode}`}
        >
          <div className="space-y-3.5">
            <div className="grid grid-cols-2 gap-3">
              <InputField label="Seller quote ($)">
                <input
                  type="number"
                  value={sellerQuote}
                  onChange={(e) => setSellerQuote(Number(e.target.value))}
                  className={`${inputClass} num`}
                />
              </InputField>
              <InputField label="Buyer target ($)">
                <input
                  type="number"
                  value={buyerTarget}
                  onChange={(e) => setBuyerTarget(Number(e.target.value))}
                  className={`${inputClass} num`}
                />
              </InputField>
              <InputField label="Confidential floor ($)">
                <input
                  type="number"
                  value={sellerFloor}
                  onChange={(e) => setSellerFloor(Number(e.target.value))}
                  className={`${inputClass} !border-[#E8A33D]/50 num`}
                />
              </InputField>
              <InputField label="Destination ISO2">
                <input
                  type="text"
                  maxLength={2}
                  value={negDest}
                  onChange={(e) => setNegDest(e.target.value.toUpperCase())}
                  className={inputClass}
                />
              </InputField>
            </div>

            <Button variant="primary" className="w-full" onClick={() => void runNegotiation()}>
              Calculate counteroffer band
            </Button>

            {negResult && (
              <div className="space-y-2.5 rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-4 text-[12.5px]">
                <div className="flex items-baseline justify-between">
                  <span className="text-[#6B7280]">Suggested counteroffer</span>
                  <span className="num font-serif text-[22px] font-semibold text-[#2F9E6E]">
                    ${negResult.suggested_counteroffer_usd}
                  </span>
                </div>
                <div className="flex justify-between num text-[#1F2933]">
                  <span>
                    Market band: ${negResult.market_benchmark_low_usd}–$
                    {negResult.market_benchmark_high_usd}
                  </span>
                  <span>Median: ${negResult.market_benchmark_median_usd}</span>
                </div>
                <p className="border-t border-[#E8E1D6] pt-2 leading-relaxed text-[#6B7280]">
                  {negResult.guidance}
                </p>
              </div>
            )}
          </div>
        </Panel>
      </div>

      <Panel
        flat
        noPadding
        title={`Verified buyer & supplier directory (${companies.length})`}
        subtitle="KYB verification, sanctions screening, and consent provenance"
        actions={
          <Button variant="secondary" size="sm" onClick={() => setShowCompForm((v) => !v)}>
            {showCompForm ? "Cancel" : "Register company"}
          </Button>
        }
      >
        {showCompForm && (
          <form
            onSubmit={(e) => void handleRegisterCompany(e)}
            className="mb-3 grid grid-cols-1 gap-3 rounded-[14px] border border-[#E8E1D6] bg-white p-4 md:grid-cols-5"
          >
            <input
              required
              placeholder="Legal company name"
              value={compName}
              onChange={(e) => setCompName(e.target.value)}
              className={`${inputClass} md:col-span-2`}
            />
            <input
              maxLength={2}
              placeholder="ISO2 (IN)"
              value={compIso}
              onChange={(e) => setCompIso(e.target.value.toUpperCase())}
              className={inputClass}
            />
            <select
              value={compRole}
              onChange={(e) => setCompRole(e.target.value as "exporter" | "importer")}
              className={inputClass}
            >
              <option value="exporter">Exporter</option>
              <option value="importer">Importer</option>
            </select>
            <div className="flex gap-2">
              <input
                placeholder="IEC / Reg ID"
                value={compIec}
                onChange={(e) => setCompIec(e.target.value)}
                className={inputClass}
              />
              <Button type="submit" variant="primary">
                Save
              </Button>
            </div>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="tb-table text-left text-[13px]">
            <thead>
              <tr>
                <th>Company</th>
                <th>Role</th>
                <th>KYB status</th>
                <th className="text-right">Risk</th>
                <th>Certifications</th>
                <th>Updated</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {companies.map((c) => (
                <tr key={c.id} className="rise-row">
                  <td>
                    <div className="font-semibold text-[#1F2933]">
                      {c.name}{" "}
                      <span className="text-[11px] font-normal text-[#6B7280]">
                        ({c.country_iso2})
                      </span>
                    </div>
                    <div className="text-[11.5px] text-[#6B7280]">{c.purchasing_contact}</div>
                  </td>
                  <td className="capitalize text-[#1F2933]">{c.role}</td>
                  <td>
                    <StatusBadge
                      tone={c.verification_status === "verified_kyb" ? "positive" : "warning"}
                    >
                      {c.verification_status}
                    </StatusBadge>
                  </td>
                  <td className="num text-right text-[#1F2933]">{c.risk_score}/100</td>
                  <td>
                    <div className="flex flex-wrap gap-1">
                      {c.certifications.slice(0, 3).map((cert) => (
                        <StatusBadge key={cert} tone="neutral">
                          {cert}
                        </StatusBadge>
                      ))}
                    </div>
                  </td>
                  <td className="num text-[12px] text-[#6B7280]">{c.last_updated}</td>
                  <td className="text-right">
                    {c.verification_status !== "verified_kyb" ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void api.verifyCompany(c.id).then(() => loadAll())}
                      >
                        Verify company
                      </Button>
                    ) : (
                      <span className="text-[12px] font-medium text-[#2F9E6E]">Verified</span>
                    )}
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
