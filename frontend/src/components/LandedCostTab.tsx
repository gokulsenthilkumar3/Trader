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
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <Panel
        className="lg:col-span-4"
        title="Calculation parameters"
        subtitle="Incoterms 2020 · No double-counting"
        actions={
          <select
            value={displayCurrency}
            onChange={(e) => setDisplayCurrency(e.target.value as DisplayCurrency)}
            aria-label="Display Currency"
            className="rounded-full border border-[#E8E1D6] bg-[#F3EEE6] px-3 py-1 text-[12px] font-semibold text-[#0F766E]"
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

            <InputField label={`Quantity (${hsMeta?.default_unit ?? "units"})`}>
              <input
                type="number"
                min={1}
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))}
                className={`${inputClass} num`}
              />
            </InputField>

            <InputField label="Factory cost / unit ($)">
              <input
                type="number"
                min={1}
                step="0.5"
                value={unitCost}
                onChange={(e) => setUnitCost(Math.max(0.1, Number(e.target.value)))}
                className={`${inputClass} num`}
              />
            </InputField>

            <InputField label="Unit weight (kg)">
              <input
                type="number"
                min={0.1}
                step="0.5"
                value={unitWeightKg}
                onChange={(e) => setUnitWeightKg(Math.max(0.1, Number(e.target.value)))}
                className={`${inputClass} num`}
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

          <div className="space-y-2.5 border-t border-[#E8E1D6] pt-3 text-[13px]">
            <label className="flex items-center justify-between gap-2 text-[#1F2933]">
              <span>Apply preferential FTA (if in force)</span>
              <input
                type="checkbox"
                checked={applyFta}
                onChange={(e) => setApplyFta(e.target.checked)}
                className="h-4 w-4 rounded border-[#E8E1D6] accent-[#0F766E]"
              />
            </label>
            <label className="flex items-center justify-between gap-2 text-[#1F2933]">
              <span>Include recoverable VAT in landed cost</span>
              <input
                type="checkbox"
                checked={includeVat}
                onChange={(e) => setIncludeVat(e.target.checked)}
                className="h-4 w-4 rounded border-[#E8E1D6] accent-[#0F766E]"
              />
            </label>
          </div>

          {hsMeta?.cbam_covered && (
            <div className="space-y-2 rounded-xl border border-[#E8A33D]/40 bg-[#E8A33D]/10 p-3.5 text-[12px]">
              <div className="font-semibold text-[#9A6312]">
                EU CBAM carbon intensity (2026+ phase)
              </div>
              <p className="text-[11.5px] text-[#6B7280]">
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
                  className={`${inputClass} num`}
                />
                <Button variant="primary" loading={loading} onClick={() => void runCalc()}>
                  Apply
                </Button>
              </div>
            </div>
          )}
        </div>
      </Panel>

      <div className="space-y-5 lg:col-span-8">
        {result && (
          <>
            <div className="grid grid-cols-2 gap-3.5 md:grid-cols-4">
              <div className="stat-card px-4 py-3.5">
                <div className="text-[12px] text-[#6B7280]">{result.incoterm} quote / unit</div>
                <div className="mt-1 num font-serif text-[20px] font-semibold text-[#1F2933]">
                  {fmt(result.quoted_price_per_unit_usd)}
                </div>
                <div className="num text-[11.5px] text-[#6B7280]">
                  Total {fmt(result.quoted_price_total_usd)}
                </div>
              </div>

              <div className="stat-card px-4 py-3.5">
                <div className="text-[12px] text-[#6B7280]">Landed cost / unit</div>
                <div className="mt-1 num font-serif text-[20px] font-semibold text-[#0F766E]">
                  {fmt(result.landed_cost_per_unit_usd)}
                </div>
                <div className="text-[11.5px] text-[#6B7280]">
                  Duty {result.applicable_duty_pct}% ({result.agreement_used ?? "MFN"})
                </div>
              </div>

              <div className="stat-card px-4 py-3.5">
                <div className="text-[12px] text-[#6B7280]">Gross spread</div>
                <div
                  className={`mt-1 num font-serif text-[20px] font-semibold ${
                    result.estimated_gross_spread_pct >= 0 ? "text-[#2F9E6E]" : "text-[#D6564A]"
                  }`}
                >
                  {result.estimated_gross_spread_pct >= 0 ? "▲" : "▼"}
                  {Math.abs(result.estimated_gross_spread_pct).toFixed(1)}%
                </div>
                <div className="num text-[11.5px] text-[#6B7280]">
                  {fmt(result.estimated_gross_spread_total_usd)} total
                </div>
              </div>

              <div className="stat-card px-4 py-3.5">
                <div className="text-[12px] text-[#6B7280]">Recoverable VAT</div>
                <div className="mt-1 num font-serif text-[20px] font-semibold text-[#1F2933]">
                  {fmt(result.recoverable_vat_per_unit_usd)}
                </div>
                <div className="num text-[11.5px] text-[#6B7280]">
                  {fmt(result.recoverable_vat_total_usd)} separate
                </div>
              </div>
            </div>

            {result.warnings.length > 0 && (
              <div className="space-y-1.5 rounded-[14px] border border-[#E8A33D]/40 bg-[#E8A33D]/10 px-4 py-3 text-[12.5px] text-[#9A6312]">
                {result.warnings.map((w, idx) => (
                  <div key={idx} className="flex items-start gap-2">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#E8A33D]" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <Panel
              flat
              noPadding
              title="Landed cost breakdown waterfall"
              subtitle={`Benchmark buyer price ${fmt(result.benchmark_buyer_price_usd)}/unit · Tariff updated ${result.tariff_retrieved_at}`}
            >
              <div className="overflow-x-auto">
                <table className="tb-table text-left text-[13px]">
                  <thead>
                    <tr>
                      <th>Cost component</th>
                      <th>In {result.incoterm} quote</th>
                      <th className="text-right">Per unit</th>
                      <th className="text-right">Total ({displayCurrency})</th>
                      <th>Basis / note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.line_items.map((item) => (
                      <tr key={item.component} className="rise-row">
                        <td className="font-medium text-[#1F2933]">{item.component}</td>
                        <td>
                          <StatusBadge tone={item.included_in_incoterm_quote ? "blue" : "neutral"}>
                            {item.included_in_incoterm_quote ? "Included" : "Buyer / Dest"}
                          </StatusBadge>
                        </td>
                        <td className="num text-right text-[#1F2933]">{fmt(item.per_unit_usd)}</td>
                        <td className="num text-right font-semibold text-[#1F2933]">
                          {fmt(item.total_usd)}
                        </td>
                        <td className="text-[12px] text-[#6B7280]">{item.note}</td>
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
