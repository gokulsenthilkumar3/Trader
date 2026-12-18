"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  CountrySummary,
  DisplayCurrency,
  FinancialPerspective,
  HSCodeSummary,
  IncotermType,
  LandedCostResponse,
} from "@/lib/types";
import { AlertCircle, Calculator, ShieldAlert } from "lucide-react";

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
  { id: "freight_forwarder", label: "Freight Forwarder" },
  { id: "importer", label: "Importer" },
  { id: "distributor", label: "Distributor" },
  { id: "retailer", label: "Retailer" },
  { id: "end_customer", label: "End Customer" },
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
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left Configuration Panel */}
      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <Calculator className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Landed Cost &amp; Incoterms 2020
            </h2>
          </div>
          <select
            value={displayCurrency}
            onChange={(e) => setDisplayCurrency(e.target.value as DisplayCurrency)}
            aria-label="Display Currency"
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-sky-300"
          >
            {CURRENCIES.map((cur) => (
              <option key={cur} value={cur}>
                {cur}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3 text-xs">
          <label className="space-y-1">
            <span className="text-slate-400">Destination Market</span>
            <select
              value={dest}
              onChange={(e) => setDest(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-slate-100"
            >
              {countries
                .filter((c) => c.iso2 !== originCountry)
                .map((c) => (
                  <option key={c.iso2} value={c.iso2}>
                    {c.name} ({c.iso2})
                  </option>
                ))}
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Incoterm 2020</span>
            <select
              value={incoterm}
              onChange={(e) => setIncoterm(e.target.value as IncotermType)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-slate-100"
            >
              {INCOTERMS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Quantity ({hsMeta?.default_unit ?? "UNITS"})</span>
            <input
              type="number"
              min={1}
              value={quantity}
              onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Factory Cost / Unit ($)</span>
            <input
              type="number"
              min={1}
              step="0.5"
              value={unitCost}
              onChange={(e) => setUnitCost(Math.max(0.1, Number(e.target.value)))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Unit Weight (kg)</span>
            <input
              type="number"
              min={0.1}
              step="0.5"
              value={unitWeightKg}
              onChange={(e) => setUnitWeightKg(Math.max(0.1, Number(e.target.value)))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Perspective</span>
            <select
              value={perspective}
              onChange={(e) => setPerspective(e.target.value as FinancialPerspective)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-slate-100"
            >
              {PERSPECTIVES.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="space-y-2 border-t border-slate-800 pt-3 text-xs">
          <label className="flex items-center justify-between gap-2 text-slate-300">
            <span>Apply Preferential FTA (if In Force)</span>
            <input
              type="checkbox"
              checked={applyFta}
              onChange={(e) => setApplyFta(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-800 text-sky-500"
            />
          </label>
          <label className="flex items-center justify-between gap-2 text-slate-300">
            <span>Include Recoverable VAT in Landed Cost</span>
            <input
              type="checkbox"
              checked={includeVat}
              onChange={(e) => setIncludeVat(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-800 text-sky-500"
            />
          </label>
        </div>

        {hsMeta?.cbam_covered && (
          <div className="space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-amber-300">
              <ShieldAlert className="h-3.5 w-3.5" />
              EU CBAM Carbon Input (2026+ Phase)
            </div>
            <p className="text-[11px] text-amber-200/80">
              Leave blank to use EU punitive default ({hsMeta.cbam_default_intensity_tco2_per_ton}{" "}
              tCO2e/t) or enter your verified MRV intensity (e.g. 1.42).
            </p>
            <div className="flex gap-2">
              <input
                type="number"
                step="0.05"
                placeholder="Verified tCO2e/tonne"
                value={verifiedCarbon}
                onChange={(e) => setVerifiedCarbon(e.target.value)}
                className="w-full rounded border border-amber-500/40 bg-slate-950 px-2 py-1.5 font-mono text-slate-100"
              />
              <button
                onClick={() => void runCalc()}
                className="rounded bg-amber-500/20 px-3 py-1.5 font-medium text-amber-200 hover:bg-amber-500/30"
              >
                Recalc
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Right Breakdown Waterfall */}
      <div className="space-y-4 lg:col-span-8">
        {result && (
          <>
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-[11px] uppercase text-slate-400">
                  {result.incoterm} Quote / Unit
                </div>
                <div className="mt-1 font-mono text-xl font-semibold text-slate-100">
                  {fmt(result.quoted_price_per_unit_usd)}
                </div>
                <div className="text-[11px] text-slate-400">
                  Total {fmt(result.quoted_price_total_usd)}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-[11px] uppercase text-slate-400">
                  Economic Landed / Unit
                </div>
                <div className="mt-1 font-mono text-xl font-semibold text-sky-400">
                  {fmt(result.landed_cost_per_unit_usd)}
                </div>
                <div className="text-[11px] text-slate-400">
                  Duty {result.applicable_duty_pct}% ({result.agreement_used ?? "MFN"})
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-[11px] uppercase text-slate-400">
                  Gross Spread vs Benchmark
                </div>
                <div
                  className={`mt-1 font-mono text-xl font-semibold ${
                    result.estimated_gross_spread_pct >= 0
                      ? "text-emerald-400"
                      : "text-rose-400"
                  }`}
                >
                  {result.estimated_gross_spread_pct >= 0 ? "+" : ""}
                  {result.estimated_gross_spread_pct}%
                </div>
                <div className="text-[11px] text-slate-400">
                  {fmt(result.estimated_gross_spread_total_usd)} total
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-[11px] uppercase text-slate-400">
                  Recoverable Import VAT
                </div>
                <div className="mt-1 font-mono text-xl font-semibold text-slate-300">
                  {fmt(result.recoverable_vat_per_unit_usd)}
                </div>
                <div className="text-[11px] text-slate-400">
                  Tracked separately ({fmt(result.recoverable_vat_total_usd)})
                </div>
              </div>
            </div>

            {result.warnings.length > 0 && (
              <div className="space-y-1.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-200">
                {result.warnings.map((w, idx) => (
                  <div key={idx} className="flex items-start gap-2">
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
              <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3">
                <h3 className="text-sm font-semibold text-slate-100">
                  Line-Item Cost Waterfall ({loading ? "Updating..." : `${displayCurrency} · FX ${fx}`})
                </h3>
                <span className="text-[11px] text-slate-400">
                  Tariff: {result.tariff_data_status} ({result.tariff_retrieved_at}) · Benchmark:{" "}
                  {fmt(result.benchmark_buyer_price_usd)}/unit
                </span>
              </div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-slate-950/60 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5">Cost Component</th>
                    <th className="px-4 py-2.5">In {result.incoterm} Quote?</th>
                    <th className="px-4 py-2.5 text-right">Per Unit</th>
                    <th className="px-4 py-2.5 text-right">Total</th>
                    <th className="px-4 py-2.5">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {result.line_items.map((item) => (
                    <tr key={item.component} className="hover:bg-slate-800/30">
                      <td className="px-4 py-2.5 font-medium text-slate-200">{item.component}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-medium ${
                            item.included_in_incoterm_quote
                              ? "bg-sky-500/15 text-sky-300"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {item.included_in_incoterm_quote ? "Included" : "Buyer / Dest"}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono text-slate-200">
                        {fmt(item.per_unit_usd)}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono text-slate-100">
                        {fmt(item.total_usd)}
                      </td>
                      <td className="px-4 py-2.5 text-[11px] text-slate-400">{item.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
