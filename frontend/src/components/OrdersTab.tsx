"use client";

import { useEffect, useState } from "react";
import { InputField, Panel, StatusBadge, inputClass } from "@/components/ui";
import { api } from "@/lib/api";
import type { FreightQuoteResponse, RiskAssessResponse, TradeOrderItem } from "@/lib/types";

export function OrdersTab({ originCountry }: { originCountry: string }) {
  const [orders, setOrders] = useState<TradeOrderItem[]>([]);
  const [orderErr, setOrderErr] = useState<string | null>(null);
  const [freight, setFreight] = useState<FreightQuoteResponse | null>(null);
  const [freightDest, setFreightDest] = useState("GB");
  const [freightMode, setFreightMode] = useState<"SEA_FCL" | "SEA_LCL" | "AIR">("SEA_FCL");
  const [risk, setRisk] = useState<RiskAssessResponse | null>(null);

  useEffect(() => {
    setOrderErr(null);
    void api
      .listOrders()
      .then(setOrders)
      .catch((err: unknown) => {
        setOrderErr(err instanceof Error ? err.message : "Failed to load orders");
      });
  }, []);

  useEffect(() => {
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

  return (
    <div className="space-y-6">
      <Panel
        flat
        noPadding
        title={`Purchase orders & document checklist (${orders.length})`}
        subtitle="Scoped to your active organization tenant"
      >
        {orderErr ? (
          <div className="rounded-xl border border-[#D6564A]/30 bg-[#D6564A]/10 p-4 text-[13px] text-[#A8382E]">
            {orderErr}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="tb-table text-left text-[13px]">
              <thead>
                <tr>
                  <th>PO reference</th>
                  <th>Counterparties</th>
                  <th>HS &amp; incoterm</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">Contract value</th>
                  <th>Status</th>
                  <th>Documents checklist</th>
                </tr>
              </thead>
              <tbody>
                {orders.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-[#6B7280]">
                      No orders visible for the current organization tenant. Switch organization in
                      the top bar or issue a PO from Marketplace.
                    </td>
                  </tr>
                ) : (
                  orders.map((o) => (
                    <tr key={o.id} className="rise-row">
                      <td className="font-semibold text-[#0F766E]">{o.id}</td>
                      <td>
                        <div className="font-medium text-[#1F2933]">
                          {o.supplier_name} → {o.buyer_name}
                        </div>
                        <div className="text-[11.5px] text-[#6B7280]">{o.payment_terms}</div>
                      </td>
                      <td className="text-[12.5px] text-[#1F2933]">
                        HS {o.hs_code} · {o.destination_iso2} · {o.incoterm}
                      </td>
                      <td className="num text-right text-[#1F2933]">
                        {o.quantity.toLocaleString()}
                      </td>
                      <td className="num text-right font-semibold text-[#1F2933]">
                        ${o.total_contract_value_usd.toLocaleString()}
                      </td>
                      <td>
                        <StatusBadge tone="blue">{o.status}</StatusBadge>
                      </td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {Object.entries(o.documents_checklist).map(([doc, st]) => (
                            <StatusBadge
                              key={doc}
                              tone={
                                st === "ready"
                                  ? "positive"
                                  : st.includes("submitted")
                                  ? "blue"
                                  : "neutral"
                              }
                            >
                              {doc}: {st}
                            </StatusBadge>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <Panel title="Indicative freight benchmark" subtitle="Non-binding lane estimate with timestamp">
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <InputField label="Destination ISO2">
                <input
                  maxLength={2}
                  value={freightDest}
                  onChange={(e) => setFreightDest(e.target.value.toUpperCase())}
                  className={inputClass}
                />
              </InputField>
              <InputField label="Mode">
                <select
                  value={freightMode}
                  onChange={(e) =>
                    setFreightMode(e.target.value as "SEA_FCL" | "SEA_LCL" | "AIR")
                  }
                  className={inputClass}
                >
                  <option value="SEA_FCL">Sea FCL</option>
                  <option value="SEA_LCL">Sea LCL</option>
                  <option value="AIR">Air freight</option>
                </select>
              </InputField>
            </div>
            {freight && (
              <div className="rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] p-4 text-[12.5px]">
                <div className="flex items-baseline justify-between">
                  <span className="text-[#6B7280]">18,000 kg lane estimate</span>
                  <span className="num font-serif text-[20px] font-semibold text-[#0F766E]">
                    ${freight.estimated_freight_usd.toLocaleString()}
                  </span>
                </div>
                <div className="mt-1 text-[#1F2933]">
                  Transit: {freight.estimated_transit_time} · Valid until {freight.valid_until_utc}
                </div>
                <div className="mt-0.5 text-[11.5px] text-[#6B7280]">{freight.source}</div>
              </div>
            )}
          </div>
        </Panel>

        <Panel
          title="Transaction risk screening"
          subtitle="Counterparty, payment instrument, and entry risk"
        >
          {risk && (
            <div className="space-y-3 text-[13px]">
              <div className="flex items-center justify-between rounded-xl border border-[#E8E1D6] bg-[#FAF7F2] px-4 py-3">
                <span className="text-[#6B7280]">Composite risk ({freightDest} · L/C)</span>
                <StatusBadge tone={risk.risk_band === "low" ? "positive" : "warning"}>
                  {risk.composite_risk_score}/100 ({risk.risk_band})
                </StatusBadge>
              </div>
              <div className="grid grid-cols-3 gap-2.5 text-center text-[12px] num">
                <div className="rounded-xl border border-[#E8E1D6] p-3">
                  <div className="text-[#6B7280]">Counterparty</div>
                  <div className="mt-1 font-semibold text-[#1F2933]">{risk.counterparty_risk}</div>
                </div>
                <div className="rounded-xl border border-[#E8E1D6] p-3">
                  <div className="text-[#6B7280]">Payment</div>
                  <div className="mt-1 font-semibold text-[#1F2933]">{risk.payment_method_risk}</div>
                </div>
                <div className="rounded-xl border border-[#E8E1D6] p-3">
                  <div className="text-[#6B7280]">Country entry</div>
                  <div className="mt-1 font-semibold text-[#1F2933]">{risk.country_entry_risk}</div>
                </div>
              </div>
              <p className="text-[12.5px] text-[#6B7280]">{risk.recommendation}</p>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
