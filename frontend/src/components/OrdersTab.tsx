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
    <div className="space-y-4">
      <Panel
        noPadding
        title={`Purchase orders & documentation checklist (${orders.length})`}
        subtitle="Scoped to your active organization tenant (BOLA/IDOR protected)"
      >
        {orderErr ? (
          <div className="p-4 text-[13px] text-[#B75F5B]">{orderErr}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] font-semibold uppercase tracking-wide text-[#687887]">
                <tr className="h-10">
                  <th className="px-4">PO ID</th>
                  <th className="px-4">Counterparties</th>
                  <th className="px-4">HS &amp; Term</th>
                  <th className="px-4 text-right">Qty</th>
                  <th className="px-4 text-right">Contract Value</th>
                  <th className="px-4">Status</th>
                  <th className="px-4">Document Checklist</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E1E6E8]">
                {orders.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-[#687887]">
                      No orders visible for the current organization tenant. Switch Org in the top
                      bar or issue a PO from Marketplace.
                    </td>
                  </tr>
                ) : (
                  orders.map((o) => (
                    <tr key={o.id} className="h-14 hover:bg-[#F4F5F3]/70">
                      <td className="px-4 font-medium text-[#37688A]">{o.id}</td>
                      <td className="px-4">
                        <div className="font-medium text-[#263746]">
                          {o.supplier_name} → {o.buyer_name}
                        </div>
                        <div className="text-[11px] text-[#687887]">{o.payment_terms}</div>
                      </td>
                      <td className="px-4 text-[12px] text-[#263746]">
                        HS {o.hs_code} · {o.destination_iso2} · {o.incoterm}
                      </td>
                      <td className="px-4 text-right tabular-nums text-[#263746]">
                        {o.quantity.toLocaleString()}
                      </td>
                      <td className="px-4 text-right tabular-nums font-semibold text-[#263746]">
                        ${o.total_contract_value_usd.toLocaleString()}
                      </td>
                      <td className="px-4">
                        <StatusBadge tone="blue">{o.status}</StatusBadge>
                      </td>
                      <td className="px-4 py-2">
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

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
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
                  <option value="AIR">Air Freight</option>
                </select>
              </InputField>
            </div>
            {freight && (
              <div className="rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] p-3 text-[12px]">
                <div className="flex items-baseline justify-between">
                  <span className="text-[#687887]">18,000 kg lane estimate</span>
                  <span className="tabular-nums text-[18px] font-semibold text-[#37688A]">
                    ${freight.estimated_freight_usd.toLocaleString()}
                  </span>
                </div>
                <div className="mt-1 text-[#263746]">
                  Transit: {freight.estimated_transit_time} · Valid until {freight.valid_until_utc}
                </div>
                <div className="mt-0.5 text-[11px] text-[#687887]">{freight.source}</div>
              </div>
            )}
          </div>
        </Panel>

        <Panel title="Transaction risk screening" subtitle="Counterparty, payment instrument, and entry risk">
          {risk && (
            <div className="space-y-3 text-[13px]">
              <div className="flex items-center justify-between rounded-lg border border-[#E1E6E8] bg-[#F9FAFA] px-4 py-3">
                <span className="text-[#687887]">Composite risk ({freightDest} · L/C)</span>
                <StatusBadge tone={risk.risk_band === "low" ? "positive" : "warning"}>
                  {risk.composite_risk_score}/100 ({risk.risk_band})
                </StatusBadge>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center text-[12px] tabular-nums">
                <div className="rounded-lg border border-[#E1E6E8] p-2.5">
                  <div className="text-[#687887]">Counterparty</div>
                  <div className="mt-0.5 font-semibold text-[#263746]">{risk.counterparty_risk}</div>
                </div>
                <div className="rounded-lg border border-[#E1E6E8] p-2.5">
                  <div className="text-[#687887]">Payment</div>
                  <div className="mt-0.5 font-semibold text-[#263746]">{risk.payment_method_risk}</div>
                </div>
                <div className="rounded-lg border border-[#E1E6E8] p-2.5">
                  <div className="text-[#687887]">Country entry</div>
                  <div className="mt-0.5 font-semibold text-[#263746]">{risk.country_entry_risk}</div>
                </div>
              </div>
              <p className="text-[12px] text-[#687887]">{risk.recommendation}</p>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
