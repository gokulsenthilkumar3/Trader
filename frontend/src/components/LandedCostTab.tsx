"use client";

import { useEffect, useState } from "react";
import { Button, InputField, Panel, StatusBadge, inputClass } from "@/components/ui";
import { api } from "@/lib/api";
import type {
  CountrySummary,
  DisplayCurrency,
  FinancialPerspective,
  HSCodeSummary,
  IncotermType,
  LandedCostResponse,
} from "@/lib/types";
import { AlertCircle } from "lucide-react";

interface LandedCostTabProps {
  originCountry: string;
  hsCode: string;
  countries: CountrySummary[];
  hsMeta: HSCodeSummary | undefined;
  initialDest?: string;
}

const INCOTERMS: IncotermType[] = ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"];
const PERSPECTIVES: { id: FinancialPerspective; label: string }[] = [
  { id: "manufacturer", label: "Manufacturer" },
  { id: "exporter", label: "Exporter" },
  { id: "freight_forwarder", label: "Freight forwarder" },
  { id: "importer", label: "Importer" },
  { id: "distributor", label: "Distributor" },
  { id: "retailer", label: "Retailer" },
  { id: "end_customer", label: "End customer" },
];
const CURRENCIES: DisplayCurrency[] = ["USD", "INR", "EUR", "GBP", "AED"];
const CURRENCY_SYM: Record<DisplayCurrency, string> = {
  USD: "$",
  INR: "₹",
  EUR: "€",
  GBP: "£",
  AED: "AED ",
};

export function LandedCostTab({
  originCountry,
  hsCode,
  countries,
  hsMeta,
  initialDest = "GB",
}: LandedCostTabProps) {
  const [dest, setDest] = useState(initialDest);
  const [quantity, setQuantity] = useState(1000);
  const [unitCost, setUnitCost] = useState(135);
  const [unitWeightKg, setUnitWeightKg] = useState(18);
  const [incoterm, setIncoterm] = useState<IncotermType>("CIF");
  const [perspective, setPerspective] = useState<FinancialPerspective>("exporter");
  const [displayCurrency, setDisplayCurrency] = useState<DisplayCurrency>("USD");
  const [applyFta, setApplyFta] = useState(true);
  const [includeVat, setIncludeVat] = useState(false);
  const [verifiedCarbon, setVerifiedCarbon] = useState<string>("");
  const [result, setResult] = useState<LandedCostResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setDest(initialDest);
  }, [initialDest]);

  useEffect(() => {
    if (hsCode === "720851") {
      setUnitCost(615);
      setUnitWeightKg(1000);
      setQuantity(100);
      setDest("DE");
    } else if (hsCode === "640399") {
      setUnitCost(18.5);
      setUnitWeightKg(1.1);
      setQuantity(2000);
    } else {
      setUnitCost(135);
      setUnitWeightKg(18);
      setQuantity(1000);
    }
  }, [hsCode]);

  const runCalc = async () => {
    setLoading(true);
    try {
      const res = await api.calculateLandedCost({
        origin_country: originCountry,
        destination_country: dest,
        hs_code: hsCode,
        quantity,
        unit_factory_cost_usd: unitCost,
        unit_weight_kg: unitWeightKg,
        incoterm,
        apply_preferential_fta: applyFta,
        include_recoverable_vat: includeVat,
        display_currency: displayCurrency,
        verified_emissions_tco2_per_ton:
          verifiedCarbon.trim() !== "" ? Number(verifiedCarbon) : null,
        perspective,
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runCalc();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    originCountry,
    dest,
    hsCode,
    quantity,
    unitCost,
    unitWeightKg,
    incoterm,
    applyFta,
    includeVat,
    perspective,
    displayCurrency,
  ]);

  const fx = result?.fx_rate_usd_to_display ?? 1;
  const sym = CURRENCY_SYM[displayCurrency];
  const fmt = (usd: number) =>
    `${sym}${(usd * fx).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Parameter Side Panel */}
      <Panel
        className="lg:col-span-4"
        title="Calculation parameters"
        subtitle="Incoterms 2020 · Non-double-counting model"
        actions={
          <select
            value={displayCurrency}
            onChange={(e) => setDisplayCurrency(e.target.value as DisplayCurrency)}
            aria-label="Display Currency"
            className="h-8 rounded-lg border border-[#E1E6E8] bg-white px-2 text-[12px] font-medium text-[#37688A]"
          >
            {CURRENCIES.map((cur) => (
              <option key={cur} value={cur}>
                {cur}
              </option>
            ))}
          </select>
        }
      >
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Destination market">
              <select
                value={dest}
                onChange={(e) => setDest(e.target.value)}
                className={inputClass}
              >
                {countries
                  .filter((c) => c.iso2 !== originCountry)
                  .map((c) => (
                    <option key={c.iso2} value={c.iso2}>
                      {c.name} ({c.iso2})
                    </option>
                  ))}
              </select>
            </InputField>

            <InputField label="Incoterm 2020">
              <select
                value={incoterm}
                onChange={(e) => setIncoterm(e.target.value as IncotermType)}
                className={inputClass}
              >
                {INCOTERMS.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </InputField>

            <InputField label={`Quantity (${hsMeta?.default_unit ?? "UNITS"})`}>
              <input
                type="number"
                min={1}
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))}
                className={`${inputClass} tabular-nums`}
              />
            </InputField>

            <InputField label="Factory cost / unit ($)">
              <input
                type="number"
                min={1}
                step="0.5"
                value={unitCost}
                onChange={(e) => setUnitCost(Math.max(0.1, Number(e.target.value)))}
                className={`${inputClass} tabular-nums`}
              />
            </InputField>

            <InputField label="Unit weight (kg)">
              <input
                type="number"
                min={0.1}
                step="0.5"
                value={unitWeightKg}
                onChange={(e) => setUnitWeightKg(Math.max(0.1, Number(e.target.value)))}
                className={`${inputClass} tabular-nums`}
              />
            </InputField>

            <InputField label="Perspective">
              <select
                value={perspective}
                onChange={(e) => setPerspective(e.target.value as FinancialPerspective)}
                className={inputClass}
              >
                {PERSPECTIVES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </InputField>
          </div>

          <div className="space-y-2.5 border-t border-[#E1E6E8] pt-3 text-[13px]">
            <label className="flex items-center justify-between gap-2 text-[#263746]">
              <span>Apply preferential FTA (if in force)</span>
              <input
                type="checkbox"
                checked={applyFta}
                onChange={(e) => setApplyFta(e.target.checked)}
                className="h-4 w-4 rounded border-[#CBD5DC] accent-[#37688A]"
              />
            </label>
            <label className="flex items-center justify-between gap-2 text-[#263746]">
              <span>Include recoverable VAT in landed cost</span>
              <input
                type="checkbox"
                checked={includeVat}
                onChange={(e) => setIncludeVat(e.target.checked)}
                className="h-4 w-4 rounded border-[#CBD5DC] accent-[#37688A]"
              />
            </label>
          </div>

          {hsMeta?.cbam_covered && (
            <div className="space-y-2 rounded-lg border border-[#C18A45]/30 bg-[#C18A45]/8 p-3 text-[12px]">
              <div className="font-semibold text-[#94662B]">
                EU CBAM carbon intensity (2026+ phase)
              </div>
              <p className="text-[11px] text-[#687887]">
                Blank uses EU default ({hsMeta.cbam_default_intensity_tco2_per_ton} tCO2e/t). Enter
                verified MRV intensity (e.g. 1.42) to recalculate.
              </p>
              <div className="flex gap-2">
                <input
                  type="number"
                  step="0.05"
                  placeholder="Verified tCO2e/t"
                  value={verifiedCarbon}
                  onChange={(e) => setVerifiedCarbon(e.target.value)}
                  className={`${inputClass} tabular-nums`}
                />
                <Button variant="primary" loading={loading} onClick={() => void runCalc()}>
                  Apply
                </Button>
              </div>
            </div>
          )}
        </div>
      </Panel>

      {/* Financial Waterfall */}
      <div className="space-y-4 lg:col-span-8">
        {result && (
          <>
            <div className="grid grid-cols-2 divide-y divide-[#E1E6E8] rounded-lg border border-[#E1E6E8] bg-white md:grid-cols-4 md:divide-x md:divide-y-0">
              <div className="px-4 py-3">
                <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
                  {result.incoterm} quote / unit
                </div>
                <div className="mt-1 tabular-nums text-[18px] font-semibold text-[#263746]">
                  {fmt(result.quoted_price_per_unit_usd)}
                </div>
                <div className="tabular-nums text-[11px] text-[#687887]">
                  Total {fmt(result.quoted_price_total_usd)}
                </div>
              </div>

              <div className="px-4 py-3">
                <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
                  Landed cost / unit
                </div>
                <div className="mt-1 tabular-nums text-[18px] font-semibold text-[#37688A]">
                  {fmt(result.landed_cost_per_unit_usd)}
                </div>
                <div className="text-[11px] text-[#687887]">
                  Duty {result.applicable_duty_pct}% ({result.agreement_used ?? "MFN"})
                </div>
              </div>

              <div className="px-4 py-3">
                <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
                  Gross spread
                </div>
                <div
                  className={`mt-1 tabular-nums text-[18px] font-semibold ${
                    result.estimated_gross_spread_pct >= 0 ? "text-[#438675]" : "text-[#B75F5B]"
                  }`}
                >
                  {result.estimated_gross_spread_pct >= 0 ? "+" : ""}
                  {result.estimated_gross_spread_pct}%
                </div>
                <div className="tabular-nums text-[11px] text-[#687887]">
                  {fmt(result.estimated_gross_spread_total_usd)} total
                </div>
              </div>

              <div className="px-4 py-3">
                <div className="text-[11px] font-medium uppercase tracking-wide text-[#687887]">
                  Recoverable VAT
                </div>
                <div className="mt-1 tabular-nums text-[18px] font-semibold text-[#263746]">
                  {fmt(result.recoverable_vat_per_unit_usd)}
                </div>
                <div className="tabular-nums text-[11px] text-[#687887]">
                  {fmt(result.recoverable_vat_total_usd)} separate
                </div>
              </div>
            </div>

            {result.warnings.length > 0 && (
              <div className="space-y-1.5 rounded-lg border border-[#C18A45]/30 bg-[#C18A45]/8 px-4 py-3 text-[12px] text-[#7D5521]">
                {result.warnings.map((w, idx) => (
                  <div key={idx} className="flex items-start gap-2">
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#C18A45]" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <Panel
              noPadding
              title="Landed cost breakdown waterfall"
              subtitle={`Tariff provenance: ${result.tariff_data_status} (${result.tariff_retrieved_at}) · Benchmark buyer price ${fmt(result.benchmark_buyer_price_usd)}/unit`}
            >
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[13px]">
                  <thead className="border-b border-[#E1E6E8] bg-[#F9FAFA] text-[11px] font-semibold uppercase tracking-wide text-[#687887]">
                    <tr className="h-10">
                      <th className="px-4">Cost component</th>
                      <th className="px-4">In {result.incoterm} quote</th>
                      <th className="px-4 text-right">Per unit</th>
                      <th className="px-4 text-right">Total ({displayCurrency})</th>
                      <th className="px-4">Basis / note</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E1E6E8]">
                    {result.line_items.map((item) => (
                      <tr key={item.component} className="h-11 hover:bg-[#F4F5F3]/70">
                        <td className="px-4 font-medium text-[#263746]">{item.component}</td>
                        <td className="px-4">
                          <StatusBadge tone={item.included_in_incoterm_quote ? "blue" : "neutral"}>
                            {item.included_in_incoterm_quote ? "Included" : "Buyer / Dest"}
                          </StatusBadge>
                        </td>
                        <td className="px-4 text-right tabular-nums text-[#263746]">
                          {fmt(item.per_unit_usd)}
                        </td>
                        <td className="px-4 text-right tabular-nums font-medium text-[#263746]">
                          {fmt(item.total_usd)}
                        </td>
                        <td className="px-4 text-[12px] text-[#687887]">{item.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </>
        )}
      </div>
    </div>
  );
}
