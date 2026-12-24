"use client";

import { RouteOptionsPanel } from "@/components/RouteOptionsPanel";
import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  DataColumn,
  DataTable,
  InputField,
  Panel,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  inputClass,
  useToast,
} from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import { triggerServerExport } from "@/lib/export";
import { formatMoney, formatProvenance, formatShortDate, isAverageOnlyTariff } from "@/lib/format";
import type {
  IncotermType,
  LandedCostLineItem,
  LandedCostRequestPayload,
} from "@/lib/types";
import {
  Calculator,
  CheckSquare,
  ChevronDown,
  ChevronUp,
  FileText,
  Info,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";

type DisplayUnitMode = "per_unit" | "per_kg" | "per_tonne";
type WaterfallMode = "total" | "per_unit";
type InsuranceBaseType = "110_CIF" | "100_CIF" | "CFR";

const INSURANCE_BASE_OPTIONS: SelectOption[] = [
  { value: "110_CIF", label: "110% of CIF (ICC Marine Standard)" },
  { value: "100_CIF", label: "100% of CIF Value" },
  { value: "CFR", label: "100% of CFR Value" },
];

const UNIT_MODE_OPTIONS: { id: DisplayUnitMode; label: string }[] = [
  { id: "per_unit", label: "Per unit" },
  { id: "per_kg", label: "Per kg" },
  { id: "per_tonne", label: "Per metric tonne" },
];

const SELLER_PERSPECTIVES = new Set(["exporter", "manufacturer", "freight_forwarder"]);

export function LandedCostTab({
  initialDestination = "GB",
}: {
  initialDestination?: string;
}) {
  const { toast } = useToast();
  const {
    hsCode,
    originCountry,
    destCountry,
    setDestCountry,
    perspective,
    currency,
    openCountryDrawer,
  } = useWorkspace();

  const destination = destCountry || initialDestination;
  const [incoterm, setIncoterm] = useState<IncotermType>("CIF");
  const [quantityInput, setQuantityInput] = useState("1000");
  const [unitCostInput, setUnitCostInput] = useState("42");
  const [unitWeightInput, setUnitWeightInput] = useState("8.5");
  const [applyFta, setApplyFta] = useState(true);
  const [includeVat, setIncludeVat] = useState(false);
  const [buyerSellPrice, setBuyerSellPrice] = useState<string>("");
  const [verifiedCbam, setVerifiedCbam] = useState<string>("");

  const [freightMode, setFreightMode] = useState<"SEA_FCL" | "SEA_LCL" | "AIR">("SEA_FCL");
  const [insuranceRateInput, setInsuranceRateInput] = useState("0.5");
  const [insuranceBase, setInsuranceBase] = useState<InsuranceBaseType>("110_CIF");
  const [unitMode, setUnitMode] = useState<DisplayUnitMode>("per_unit");
  const [waterfallMode, setWaterfallMode] = useState<WaterfallMode>("total");

  const [showAdvanced, setShowAdvanced] = useState(false);
  const [freightSensitivityPct, setFreightSensitivityPct] = useState(0);
  const [fxSensitivityPct, setFxSensitivityPct] = useState(0);
  const [overridePackaging, setOverridePackaging] = useState("");
  const [overrideInland, setOverrideInland] = useState("");
  const [overrideDocs, setOverrideDocs] = useState("");
  const [overrideIntlFreight, setOverrideIntlFreight] = useState("");
  const [overrideInsurance, setOverrideInsurance] = useState("");
  const [overrideClearance, setOverrideClearance] = useState("");
  const [checkedDocs, setCheckedDocs] = useState<Record<string, boolean>>({});
  const [exportingDoc, setExportingDoc] = useState<string | null>(null);

  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });

  const metadataQuery = useQuery({
    queryKey: ["reference-metadata", hsCode, originCountry, perspective],
    queryFn: () =>
      api.getReferenceMetadata({ hs_code: hsCode, origin: originCountry, perspective }),
  });

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });

  const parsedQty = Math.max(1, Math.round(Number(quantityInput) || 1));
  const parsedCost = Math.max(0.01, Number(unitCostInput) || 0.01);
  const parsedWeight = Math.max(0.01, Number(unitWeightInput) || 0.01);
  const parsedInsRate = Math.min(5, Math.max(0, Number(insuranceRateInput) || 0));

  const requestPayload: LandedCostRequestPayload = useMemo(
    () => ({
      origin_country: originCountry,
      destination_country: destination,
      hs_code: hsCode,
      quantity: parsedQty,
      unit_factory_cost_usd: parsedCost,
      unit_weight_kg: parsedWeight,
      incoterm,
      apply_preferential_fta: applyFta,
      include_recoverable_vat: includeVat,
      display_currency: currency,
      target_buyer_selling_price_usd: buyerSellPrice.trim() ? Number(buyerSellPrice) : null,
      verified_emissions_tco2_per_ton: verifiedCbam.trim() ? Number(verifiedCbam) : null,
      perspective,
      export_packaging_total_usd: overridePackaging.trim() ? Number(overridePackaging) : null,
      inland_freight_total_usd: overrideInland.trim() ? Number(overrideInland) : null,
      export_docs_total_usd: overrideDocs.trim() ? Number(overrideDocs) : null,
      international_freight_total_usd: overrideIntlFreight.trim()
        ? Number(overrideIntlFreight)
        : null,
      insurance_total_usd: overrideInsurance.trim() ? Number(overrideInsurance) : null,
      insurance_pct_of_cif: parsedInsRate,
      insurance_base: insuranceBase,
      destination_clearance_total_usd: overrideClearance.trim()
        ? Number(overrideClearance)
        : null,
      freight_mode: freightMode,
      freight_sensitivity_pct: freightSensitivityPct,
      fx_sensitivity_pct: fxSensitivityPct,
    }),
    [
      originCountry,
      destination,
      hsCode,
      parsedQty,
      parsedCost,
      parsedWeight,
      incoterm,
      applyFta,
      includeVat,
      currency,
      buyerSellPrice,
      verifiedCbam,
      perspective,
      overridePackaging,
      overrideInland,
      overrideDocs,
      overrideIntlFreight,
      overrideInsurance,
      parsedInsRate,
      insuranceBase,
      overrideClearance,
      freightMode,
      freightSensitivityPct,
      fxSensitivityPct,
    ]
  );

  const calcQuery = useQuery({
    queryKey: ["landed-cost", requestPayload],
    queryFn: () => api.calculateLandedCost(requestPayload),
  });

  const scenariosQuery = useQuery({
    queryKey: ["landed-cost-scenarios", requestPayload],
    queryFn: () => api.calculateLandedCostScenarios(requestPayload),
  });

  const fxRates = useMemo(() => fxQuery.data?.rates ?? { USD: 1 }, [fxQuery.data?.rates]);
  const fxMult = currency === "USD" ? 1 : fxRates[currency] ?? 1;
  const res = calcQuery.data;
  const isSellerPerspective = SELLER_PERSPECTIVES.has(perspective);

  const unitDivisor = useMemo(() => {
    const totalKg = parsedQty * parsedWeight;
    if (unitMode === "per_kg") return Math.max(0.01, totalKg);
    if (unitMode === "per_tonne") return Math.max(0.0001, totalKg / 1000);
    return parsedQty;
  }, [unitMode, parsedQty, parsedWeight]);

  const unitSuffix = unitMode === "per_kg" ? "/ kg" : unitMode === "per_tonne" ? "/ t" : "/ unit";

  const countryOptions = useMemo<SelectOption[]>(
    () =>
      (countriesQuery.data?.items ?? []).map((c) => ({
        value: c.iso2,
        label: c.name,
        group: c.region,
        prefix: c.flag_emoji,
        sublabel: c.iso2,
      })),
    [countriesQuery.data]
  );

  const incotermOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.incoterms ?? []).map((i) => ({ value: i.code, label: i.label })),
    [metadataQuery.data?.incoterms]
  );

  const freightModeOptions = useMemo<SelectOption[]>(
    () =>
      (metadataQuery.data?.freight_modes ?? []).map((m) => ({
        value: m.code,
        label: m.label,
      })),
    [metadataQuery.data?.freight_modes]
  );

  const waterfallOption = useMemo(() => {
    if (!res) return {};
    const items = res.line_items.filter((li) => li.scope !== "cash_flow_recoverable");
    const labels: string[] = [];
    const baseData: number[] = [];
    const stepData: {
      value: number;
      pctShare: number;
      itemStyle: { color: string; borderRadius: number[] };
    }[] = [];

    const totalBaseUsd = Math.max(0.01, res.total_landed_cost_usd);
    let running = 0;
    for (const li of items) {
      const usdVal = waterfallMode === "per_unit" ? li.per_unit_usd : li.total_usd;
      const val = Number((usdVal * fxMult).toFixed(2));
      const pctShare = Number(((li.total_usd / totalBaseUsd) * 100).toFixed(1));
      labels.push(li.component);
      baseData.push(Number(running.toFixed(2)));
      const color =
        li.scope === "seller_quote"
          ? "#0F766E"
          : li.component.toLowerCase().includes("duty") || li.component.toLowerCase().includes("cbam")
          ? "#E8A33D"
          : "#315F85";
      stepData.push({ value: val, pctShare, itemStyle: { color, borderRadius: [6, 6, 0, 0] } });
      running += val;
    }

    labels.push("Total Landed (Excl. VAT)");
    baseData.push(0);
    stepData.push({
      value: Number(running.toFixed(2)),
      pctShare: 100,
      itemStyle: { color: "#1F2933", borderRadius: [6, 6, 0, 0] },
    });

    return {
      animationDuration: 550,
      animationEasing: "cubicOut" as const,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [];
          const bar = arr[1] as { name?: string; data?: { value?: number; pctShare?: number } } | undefined;
          if (!bar || bar.data?.value === undefined) return "";
          return `<strong>${bar.name}</strong><br/>${
            waterfallMode === "per_unit" ? "Per unit" : "Shipment"
          }: <b>${currency} ${bar.data.value.toLocaleString()}</b> (${bar.data.pctShare ?? 0}% of landed)`;
        },
      },
      grid: { left: 72, right: 20, top: 20, bottom: 60 },
      xAxis: {
        type: "category",
        data: labels,
        axisLabel: { color: "#64748B", fontSize: 11, rotate: 20 },
        axisLine: { lineStyle: { color: "#E8E1D6" } },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          color: "#64748B",
          fontSize: 11,
          formatter: (v: number) =>
            v >= 1000 ? `${currency} ${(v / 1000).toFixed(1)}k` : `${currency} ${v.toFixed(0)}`,
        },
        splitLine: { lineStyle: { color: "#EFE9DF" } },
      },
      series: [
        {
          name: "Base",
          type: "bar",
          stack: "waterfall",
          itemStyle: { borderColor: "transparent", color: "transparent" },
          emphasis: { itemStyle: { borderColor: "transparent", color: "transparent" } },
          data: baseData,
        },
        {
          name: waterfallMode === "per_unit" ? `Per unit (${currency})` : `Cost (${currency})`,
          type: "bar",
          stack: "waterfall",
          data: stepData,
        },
      ],
    };
  }, [res, fxMult, currency, waterfallMode]);

  const waterfallCsv = useMemo(() => {
    if (!res) return [];
    return res.line_items.map((li) => ({
      component: li.component,
      scope: li.scope,
      total_converted: Number((li.total_usd * fxMult).toFixed(2)),
      per_unit_converted: Number((li.per_unit_usd * fxMult).toFixed(2)),
      currency,
      source: li.source_label || formatProvenance(undefined, li.source_id),
    }));
  }, [res, fxMult, currency]);

  const orderedLineItems = useMemo(() => {
    if (!res) return [];
    const sellerItems = res.line_items.filter((li) => li.scope === "seller_quote");
    const buyerItems = res.line_items.filter((li) => li.scope === "buyer_cost");
    const vatItems = res.line_items.filter((li) => li.scope === "cash_flow_recoverable");
    return isSellerPerspective
      ? [...sellerItems, ...buyerItems, ...vatItems]
      : [...res.line_items];
  }, [res, isSellerPerspective]);

  const ledgerColumns: DataColumn<LandedCostLineItem>[] = [
    {
      key: "component",
      header: "Component",
      render: (item) => <span className="font-medium text-[var(--ink)]">{item.component}</span>,
      exportValue: (item) => item.component,
    },
    {
      key: "scope",
      header: "Leg / scope",
      render: (item) => {
        if (item.scope === "seller_quote") {
          return <Badge tone="blue">{`Seller · ${incoterm}`}</Badge>;
        }
        if (item.scope === "cash_flow_recoverable") {
          return <Badge tone="warning">Cash-flow VAT (excl. landed)</Badge>;
        }
        return <Badge tone="neutral">Buyer import leg</Badge>;
      },
      exportValue: (item) =>
        item.scope === "seller_quote"
          ? `Seller (${incoterm})`
          : item.scope === "cash_flow_recoverable"
          ? "Recoverable VAT cash flow"
          : "Buyer import leg",
    },
    {
      key: "per_unit",
      header: `Rate ${unitSuffix} (${currency})`,
      align: "right",
      render: (item) => (
        <span className="num text-[var(--ink)]">
          {formatMoney(item.total_usd / unitDivisor, currency, fxRates)}
        </span>
      ),
      exportValue: (item) => Number(((item.total_usd / unitDivisor) * fxMult).toFixed(2)),
    },
    {
      key: "total",
      header: `Total (${currency})`,
      align: "right",
      render: (item) => (
        <span className="num font-semibold text-[var(--ink)]">
          {formatMoney(item.total_usd, currency, fxRates)}
        </span>
      ),
      exportValue: (item) => Number((item.total_usd * fxMult).toFixed(2)),
    },
    {
      key: "source",
      header: "Method & provenance",
      render: (item) => (
        <div className="space-y-0.5 text-[11.5px] text-[var(--muted)]">
          <div className="text-[var(--ink)]">{item.note}</div>
          {item.source_label && <div>Source: {item.source_label}</div>}
        </div>
      ),
      exportValue: (item) => `${item.note} (${item.source_label || item.source_id})`,
    },
  ];

  const handleGenerateTradeDoc = async (docType: "proforma" | "quote") => {
    if (!res) return;
    setExportingDoc(docType);
    try {
      const title =
        docType === "proforma"
          ? `Proforma Invoice — HS ${res.hs_code} (${res.origin_country} to ${res.destination_country})`
          : `Commercial Export Quotation (${res.incoterm}) — HS ${res.hs_code}`;
      await triggerServerExport({
        format: "pdf",
        title,
        subtitle: `Incoterm ${res.incoterm} · Quantity ${res.quantity.toLocaleString()} units · Currency ${currency} (FX as of ${formatShortDate(
          res.fx_rate_as_of
        )})`,
        summary_lines: [
          `Route: ${res.origin_country} -> ${res.destination_country} | Mode: ${freightMode}`,
          `Seller Quote (${res.incoterm}): ${formatMoney(res.quoted_price_total_usd, currency, fxRates)} (${formatMoney(
            res.quoted_price_per_unit_usd,
            currency,
            fxRates
          )}/unit)`,
          `Total Landed Cost (Excl. Recoverable VAT): ${formatMoney(
            res.total_landed_cost_usd,
            currency,
            fxRates
          )}`,
          `Recoverable Import VAT (${res.recoverable_vat.rate_pct ?? 0}%): ${formatMoney(
            res.recoverable_vat_total_usd,
            currency,
            fxRates
          )} [Reclaimable border cash flow]`,
          `Tariff basis: ${res.agreement_used ?? "MFN"} (${res.applicable_duty_pct}%) — ${
            res.tariff_source_label
          }`,
        ],
        rows: res.line_items.map((li) => ({
          component: li.component,
          scope: li.scope,
          per_unit: formatMoney(li.per_unit_usd, currency, fxRates),
          total: formatMoney(li.total_usd, currency, fxRates),
          source: li.source_label || li.note,
        })),
        filename: `tradebridge-${docType}-${res.hs_code}-${res.origin_country}-${res.destination_country}`,
      });
      toast({
        title: `${docType === "proforma" ? "Proforma Invoice" : "Commercial Quote"} exported`,
        description: `Downloaded PDF for HS ${res.hs_code} to ${res.destination_country}.`,
        tone: "success",
      });
    } catch (err) {
      toast({
        title: "Document export failed",
        description: (err as Error).message,
        tone: "error",
      });
    } finally {
      setExportingDoc(null);
    }
  };

  const toggleDocReady = (doc: string) => {
    setCheckedDocs((prev) => ({ ...prev, [doc]: !prev[doc] }));
  };

  const spreadHeadline = useMemo(() => {
    if (!res) return null;
    if (res.benchmark_price_source === "USER_INPUT") {
      return {
        label: isSellerPerspective ? "Quoted net profit" : "Target resale spread",
        pct: isSellerPerspective
          ? res.seller_summary.est_margin_pct ?? res.estimated_gross_spread_pct
          : res.estimated_gross_spread_pct,
        totalUsd: isSellerPerspective
          ? res.seller_summary.est_profit_usd ?? res.estimated_gross_spread_total_usd
          : res.estimated_gross_spread_total_usd,
        sublabel: "Based on your entered selling price",
        isEstimate: false,
      };
    }
    if (res.benchmark_price_source === "UN_COMTRADE_UNIT_VALUE") {
      return {
        label: "UN Comtrade market spread (ref)",
        pct: res.estimated_gross_spread_pct,
        totalUsd: res.estimated_gross_spread_total_usd,
        sublabel: `Vs. ${formatMoney(res.benchmark_buyer_price_usd, currency, fxRates)} avg import unit value`,
        isEstimate: true,
      };
    }
    return {
      label: "Selling price benchmark",
      pct: null,
      totalUsd: null,
      sublabel: "No Comtrade benchmark recorded — enter price override to calculate margin",
      isEstimate: true,
    };
  }, [res, isSellerPerspective, currency, fxRates]);

  return (
    <div className="space-y-6">
      <RouteOptionsPanel origin={originCountry} destination={destination} />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <Panel
            title="Shipment parameters"
            subtitle={
              res
                ? `HS ${hsCode} · ${originCountry} → ${destination} · 1 USD = ${(
                    res.fx_rate_usd_to_display || 1
                  ).toFixed(2)} ${currency}${
                    res.fx_rate_as_of ? ` (As of ${formatShortDate(res.fx_rate_as_of)})` : ""
                  }`
                : `Computing HS ${hsCode} from ${originCountry} (${currency})`
            }
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="blue" title="Controlled globally from top Context Bar">
                  {perspective.replace(/_/g, " ")} view
                </Badge>
                <Button size="sm" variant="primary" onClick={() => void calcQuery.refetch()}>
                  <Calculator className="h-3.5 w-3.5" />
                  Recalculate
                </Button>
              </div>
            }
          >
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              <InputField label="Destination market">
                <SelectCombobox
                  ariaLabel="Destination market"
                  options={countryOptions}
                  value={destination}
                  onChange={setDestCountry}
                  placeholder="Pick destination…"
                />
              </InputField>

              <InputField label="Incoterm (ICC 2020)">
                <SelectCombobox
                  ariaLabel="Incoterm"
                  searchable={false}
                  options={incotermOptions}
                  value={incoterm}
                  onChange={(v) => setIncoterm(v as IncotermType)}
                />
              </InputField>

              <InputField label="Shipment quantity (units)">
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={quantityInput}
                  onChange={(e) => setQuantityInput(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>

              <InputField label="Freight mode">
                <SelectCombobox
                  ariaLabel="Freight mode"
                  searchable={false}
                  options={freightModeOptions}
                  value={freightMode}
                  onChange={(v) => setFreightMode(v as "SEA_FCL" | "SEA_LCL" | "AIR")}
                />
              </InputField>

              <InputField label="Factory unit cost (USD)">
                <input
                  type="number"
                  min="0.01"
                  step="any"
                  value={unitCostInput}
                  onChange={(e) => setUnitCostInput(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>

              <InputField label="Unit net weight (kg)">
                <input
                  type="number"
                  min="0.01"
                  step="any"
                  value={unitWeightInput}
                  onChange={(e) => setUnitWeightInput(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>

              <InputField label="Insurance base">
                <SelectCombobox
                  ariaLabel="Marine insurance base"
                  searchable={false}
                  options={INSURANCE_BASE_OPTIONS}
                  value={insuranceBase}
                  onChange={(v) => setInsuranceBase(v as InsuranceBaseType)}
                />
              </InputField>

              <InputField label="Marine insurance rate (%)">
                <input
                  type="number"
                  min="0"
                  max="5"
                  step="any"
                  value={insuranceRateInput}
                  onChange={(e) => setInsuranceRateInput(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>

              <InputField label="Selling price override (USD/unit)">
                <input
                  type="number"
                  min="0"
                  step="any"
                  placeholder="Optional UN Comtrade benchmark"
                  value={buyerSellPrice}
                  onChange={(e) => setBuyerSellPrice(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>

              <InputField label="Verified CBAM emissions (tCO2/t)">
                <input
                  type="number"
                  min="0"
                  step="any"
                  placeholder="Optional EU default override"
                  value={verifiedCbam}
                  onChange={(e) => setVerifiedCbam(e.target.value)}
                  className={`${inputClass} num`}
                />
              </InputField>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--line)] pt-3.5">
              <div className="flex flex-wrap gap-4 text-[12.5px] text-[var(--ink)]">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={applyFta}
                    onChange={(e) => setApplyFta(e.target.checked)}
                    className="h-4 w-4 accent-[var(--brand)]"
                  />
                  Apply preferential FTA tariff
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={includeVat}
                    onChange={(e) => setIncludeVat(e.target.checked)}
                    className="h-4 w-4 accent-[var(--brand)]"
                  />
                  Show border VAT in ledger
                </label>
              </div>

              <div className="flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 p-0.5 text-[11px]">
                {UNIT_MODE_OPTIONS.map((u) => (
                  <button
                    key={u.id}
                    type="button"
                    onClick={() => setUnitMode(u.id)}
                    className={`rounded-full px-2.5 py-1 font-medium transition ${
                      unitMode === u.id
                        ? "bg-[var(--brand)] text-white"
                        : "text-[var(--muted)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {u.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Collapsible Per-Line Cost Overrides + Sensitivity Stress Sliders */}
            <div className="mt-3 border-t border-[var(--line)] pt-3">
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                className="flex w-full items-center justify-between rounded-xl px-2 py-1.5 text-[12px] font-semibold text-[var(--ink)] hover:bg-[var(--surface-2)]/60"
              >
                <span className="inline-flex items-center gap-1.5">
                  <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--brand)]" />
                  Per-line overrides &amp; freight / FX sensitivity sliders
                </span>
                {showAdvanced ? (
                  <ChevronUp className="h-4 w-4 text-[var(--muted)]" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-[var(--muted)]" />
                )}
              </button>

              {showAdvanced && (
                <div className="mt-3 space-y-3 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/40 p-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <div className="flex justify-between text-[11.5px]">
                        <span className="text-[var(--muted)]">Freight rate sensitivity</span>
                        <span className="num font-semibold text-[var(--brand)]">
                          {freightSensitivityPct > 0 ? "+" : ""}
                          {freightSensitivityPct}%
                        </span>
                      </div>
                      <input
                        type="range"
                        min={-30}
                        max={60}
                        step={5}
                        value={freightSensitivityPct}
                        onChange={(e) => setFreightSensitivityPct(Number(e.target.value))}
                        className="mt-1 w-full accent-[var(--brand)]"
                      />
                    </div>
                    <div>
                      <div className="flex justify-between text-[11.5px]">
                        <span className="text-[var(--muted)]">FX rate sensitivity</span>
                        <span className="num font-semibold text-[var(--brand)]">
                          {fxSensitivityPct > 0 ? "+" : ""}
                          {fxSensitivityPct}%
                        </span>
                      </div>
                      <input
                        type="range"
                        min={-20}
                        max={20}
                        step={2}
                        value={fxSensitivityPct}
                        onChange={(e) => setFxSensitivityPct(Number(e.target.value))}
                        className="mt-1 w-full accent-[var(--brand)]"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    <InputField label="Export pack (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Auto"
                        value={overridePackaging}
                        onChange={(e) => setOverridePackaging(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Inland haul (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Auto"
                        value={overrideInland}
                        onChange={(e) => setOverrideInland(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Export docs (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Auto"
                        value={overrideDocs}
                        onChange={(e) => setOverrideDocs(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Intl freight (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Live lane"
                        value={overrideIntlFreight}
                        onChange={(e) => setOverrideIntlFreight(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Insurance (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Auto ICC"
                        value={overrideInsurance}
                        onChange={(e) => setOverrideInsurance(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Clearance (USD)">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="Auto"
                        value={overrideClearance}
                        onChange={(e) => setOverrideClearance(e.target.value)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                  </div>
                </div>
              )}
            </div>
          </Panel>
        </div>

        <div className="space-y-5 lg:col-span-7">
          {calcQuery.isError && (
            <div className="flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
              <span>
                Landed-cost engine error: {(calcQuery.error as Error).message}
                {Object.entries(fieldErrorsOf(calcQuery.error)).length > 0 && (
                  <ul className="mt-1 list-disc pl-5 text-[12px]">
                    {Object.entries(fieldErrorsOf(calcQuery.error)).map(([field, msg]) => (
                      <li key={field}>
                        <strong>{field.replace(/_/g, " ")}</strong>: {msg}
                      </li>
                    ))}
                  </ul>
                )}
              </span>
              <Button size="sm" onClick={() => void calcQuery.refetch()}>
                Retry
              </Button>
            </div>
          )}

          {calcQuery.isLoading ? (
            <Panel title="Calculating landed cost">
              <SkeletonRows rows={4} />
            </Panel>
          ) : res ? (
            <div aria-live="polite" className="space-y-4">
              {isSellerPerspective ? (
                <>
                  <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
                    <div className="stat-card p-4">
                      <div className="text-[12px] text-[var(--muted)]">
                        {res.incoterm} seller quote
                      </div>
                      <div className="num mt-1 font-serif text-[26px] font-semibold text-[var(--brand)]">
                        {formatMoney(res.quoted_price_total_usd, currency, fxRates)}
                      </div>
                      <div className="num text-[11.5px] text-[var(--muted)]">
                        {formatMoney(res.quoted_price_total_usd / unitDivisor, currency, fxRates)}{" "}
                        {unitSuffix}
                      </div>
                    </div>

                    <div className="stat-card p-4">
                      <div className="text-[12px] text-[var(--muted)]">Seller export costs</div>
                      <div className="num mt-1 font-serif text-[26px] font-semibold text-[var(--ink)]">
                        {formatMoney(
                          res.seller_summary.seller_export_costs_total_usd,
                          currency,
                          fxRates
                        )}
                      </div>
                      <div className="num text-[11.5px] text-[var(--muted)]">
                        Export logistics overhead:{" "}
                        {formatMoney(
                          res.seller_summary.export_logistics_overhead_usd,
                          currency,
                          fxRates
                        )}
                      </div>
                    </div>

                    <div className="stat-card p-4">
                      <div className="flex items-center justify-between gap-1 text-[12px] text-[var(--muted)]">
                        <span>{spreadHeadline?.label}</span>
                        {spreadHeadline?.isEstimate && (
                          <Badge tone="neutral" className="text-[10px]">
                            Ref
                          </Badge>
                        )}
                      </div>
                      <div
                        className={`num mt-1 font-serif text-[26px] font-semibold ${
                          spreadHeadline?.pct === null || spreadHeadline?.pct === undefined
                            ? "text-[var(--muted)]"
                            : spreadHeadline.pct >= 0
                            ? "text-[var(--good)]"
                            : "text-[var(--bad)]"
                        }`}
                      >
                        {spreadHeadline?.pct !== null && spreadHeadline?.pct !== undefined
                          ? `${spreadHeadline.pct.toFixed(1)}%`
                          : "—"}
                      </div>
                      <div className="text-[11px] text-[var(--muted)]">
                        {spreadHeadline?.totalUsd !== null && spreadHeadline?.totalUsd !== undefined
                          ? `${formatMoney(spreadHeadline.totalUsd, currency, fxRates)} · ${
                              spreadHeadline.sublabel
                            }`
                          : spreadHeadline?.sublabel}
                      </div>
                    </div>
                  </div>

                  {/* Secondary Buyer Import Leg Panel when viewing as Seller */}
                  <div className="grid grid-cols-1 gap-3 rounded-[14px] border border-dashed border-[var(--line)] bg-[var(--surface-2)]/40 p-3.5 sm:grid-cols-3">
                    <div>
                      <div className="text-[11px] font-medium text-[var(--muted)]">
                        Buyer landed cost (excl. VAT)
                      </div>
                      <div className="num text-[16px] font-semibold text-[var(--ink)]">
                        {formatMoney(res.total_landed_cost_usd, currency, fxRates)}
                      </div>
                      <div className="num text-[11px] text-[var(--muted)]">
                        {formatMoney(res.total_landed_cost_usd / unitDivisor, currency, fxRates)}{" "}
                        {unitSuffix}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-medium text-[var(--muted)]">
                        Buyer import duty &amp; CBAM
                      </div>
                      <div className="num text-[16px] font-semibold text-[var(--ink)]">
                        {res.applicable_duty_pct.toFixed(1)}% duty ·{" "}
                        {formatMoney(res.cbam_total_usd, currency, fxRates)} CBAM
                      </div>
                      <div className="text-[11px] text-[var(--muted)]">
                        {res.agreement_used ?? "MFN applied tariff"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-medium text-[var(--muted)]">
                        Benchmark price provenance
                      </div>
                      <div className="text-[12px] font-medium text-[var(--ink)]">
                        {res.benchmark_buyer_price_usd > 0
                          ? `${formatMoney(res.benchmark_buyer_price_usd, currency, fxRates)} / unit`
                          : "Unpriced"}
                      </div>
                      <div className="text-[11px] text-[var(--muted)]">
                        {res.benchmark_price_source_label}
                      </div>
                    </div>
                  </div>
                </>
              ) : (
                <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
                  <div className="stat-card p-4">
                    <div className="text-[12px] text-[var(--muted)]">
                      Total landed cost (excl. VAT)
                    </div>
                    <div className="num mt-1 font-serif text-[26px] font-semibold text-[var(--brand)]">
                      {formatMoney(res.total_landed_cost_usd, currency, fxRates)}
                    </div>
                    <div className="num text-[11.5px] text-[var(--muted)]">
                      {formatMoney(res.total_landed_cost_usd / unitDivisor, currency, fxRates)}{" "}
                      {unitSuffix}
                    </div>
                  </div>

                  <div className="stat-card p-4">
                    <div className="text-[12px] text-[var(--muted)]">
                      {res.incoterm} seller quote
                    </div>
                    <div className="num mt-1 font-serif text-[26px] font-semibold text-[var(--ink)]">
                      {formatMoney(res.quoted_price_total_usd, currency, fxRates)}
                    </div>
                    <div className="num text-[11.5px] text-[var(--muted)]">
                      Duty {res.applicable_duty_pct.toFixed(1)}% · Clearance:{" "}
                      {formatMoney(res.seller_summary.buyer_leg_costs_total_usd, currency, fxRates)}
                    </div>
                  </div>

                  <div className="stat-card p-4">
                    <div className="text-[12px] text-[var(--muted)]">{spreadHeadline?.label}</div>
                    <div
                      className={`num mt-1 font-serif text-[26px] font-semibold ${
                        spreadHeadline?.pct !== null &&
                        spreadHeadline?.pct !== undefined &&
                        spreadHeadline.pct >= 0
                          ? "text-[var(--good)]"
                          : "text-[var(--muted)]"
                      }`}
                    >
                      {spreadHeadline?.pct !== null && spreadHeadline?.pct !== undefined
                        ? `${spreadHeadline.pct.toFixed(1)}%`
                        : "—"}
                    </div>
                    <div className="text-[11px] text-[var(--muted)]">{spreadHeadline?.sublabel}</div>
                  </div>
                </div>
              )}

              {/* Separate Recoverable Import VAT Cash-Flow Block (Never added to Landed Cost) */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E8A33D]/40 bg-[#E8A33D]/10 px-4 py-3">
                <div className="flex items-start gap-2.5">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#B46E0F]" />
                  <div>
                    <div className="text-[12.5px] font-semibold text-[var(--ink)]">
                      Recoverable Import VAT / GST ({res.recoverable_vat.rate_pct ?? 0}%) — Cash-flow
                      item, excluded from landed cost
                    </div>
                    <div className="text-[11.5px] text-[var(--muted)]">
                      {res.recoverable_vat.note}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="num font-serif text-[18px] font-semibold text-[#B46E0F]">
                    {formatMoney(res.recoverable_vat_total_usd, currency, fxRates)}
                  </div>
                  <div className="num text-[11px] text-[var(--muted)]">
                    {formatMoney(res.recoverable_vat_total_usd / unitDivisor, currency, fxRates)}{" "}
                    {unitSuffix}
                  </div>
                </div>
              </div>

              <EChartBox
                title="Landed-cost waterfall (excl. recoverable VAT)"
                subtitle={`Cumulative cost buildup from factory gate to customs-cleared warehouse (${currency})`}
                option={waterfallOption}
                height={300}
                csvRows={waterfallCsv}
                fileBaseName={`landed-cost-waterfall-${hsCode}-${destination}`}
                headerActions={
                  <div className="flex items-center rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 p-0.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setWaterfallMode("total")}
                      className={`rounded-full px-2.5 py-0.5 font-medium ${
                        waterfallMode === "total"
                          ? "bg-[var(--brand)] text-white"
                          : "text-[var(--muted)]"
                      }`}
                    >
                      Total
                    </button>
                    <button
                      type="button"
                      onClick={() => setWaterfallMode("per_unit")}
                      className={`rounded-full px-2.5 py-0.5 font-medium ${
                        waterfallMode === "per_unit"
                          ? "bg-[var(--brand)] text-white"
                          : "text-[var(--muted)]"
                      }`}
                    >
                      Per unit
                    </button>
                  </div>
                }
              />
            </div>
          ) : null}
        </div>
      </div>

      {/* Required Documents + Quote / Proforma Invoice Generation */}
      {res && (
        <Panel
          title="Export documentation & commercial instruments"
          subtitle="Required border filings for this corridor and downloadable commercial PDFs"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="ghost"
                disabled={Boolean(exportingDoc)}
                onClick={() => void handleGenerateTradeDoc("quote")}
              >
                <FileText className="h-3.5 w-3.5" />
                {exportingDoc === "quote" ? "Generating…" : "Download Quote PDF"}
              </Button>
              <Button
                size="sm"
                variant="primary"
                disabled={Boolean(exportingDoc)}
                onClick={() => void handleGenerateTradeDoc("proforma")}
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                {exportingDoc === "proforma" ? "Generating…" : "Proforma Invoice PDF"}
              </Button>
            </div>
          }
        >
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {res.required_documents.map((doc) => {
              const ready = Boolean(checkedDocs[doc]);
              return (
                <button
                  key={doc}
                  type="button"
                  onClick={() => toggleDocReady(doc)}
                  className={`flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left text-[12.5px] transition ${
                    ready
                      ? "border-[var(--good)]/50 bg-[#2F9E6E]/10 text-[var(--ink)]"
                      : "border-[var(--line)] bg-[var(--surface-2)]/40 text-[var(--ink)] hover:border-[var(--brand)]"
                  }`}
                >
                  <span className="inline-flex items-center gap-2 font-medium">
                    <CheckSquare
                      className={`h-4 w-4 shrink-0 ${
                        ready ? "text-[var(--good)]" : "text-[var(--muted)]"
                      }`}
                    />
                    {doc}
                  </span>
                  <Badge tone={ready ? "positive" : "neutral"}>
                    {ready ? "Verified" : "Required"}
                  </Badge>
                </button>
              );
            })}
          </div>
        </Panel>
      )}

      {/* Line-item Ledger & Provenance */}
      {res && (
        <Panel
          title="Line-item ledger & provenance"
          subtitle={`Duty ${res.applicable_duty_pct}% · Recoverable VAT (cash flow) ${formatMoney(
            res.recoverable_vat_total_usd,
            currency,
            fxRates
          )} · CBAM ${formatMoney(res.cbam_total_usd, currency, fxRates)}`}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={res.agreement_used ? "positive" : "neutral"}>
                {res.agreement_used ?? "MFN Applied Tariff"}
              </Badge>
              <Button size="sm" variant="ghost" onClick={() => openCountryDrawer(res.destination_country)}>
                Inspect {res.destination_country} verdict
              </Button>
            </div>
          }
        >
          <DataTable
            data={orderedLineItems}
            columns={ledgerColumns}
            rowKey={(item) => item.component}
            exportTitle={`Landed Cost Ledger HS ${hsCode} ${originCountry}-${destination}`}
          />

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-3 text-[11.5px] text-[var(--muted)]">
            <span>
              Tariff &amp; duty source:{" "}
              <strong className="font-medium text-[var(--ink)]">
                {res.tariff_source_label ||
                  formatProvenance(
                    res.tariff_source_label,
                    res.tariff_source,
                    res.tariff_data_status,
                    res.tariff_retrieved_at
                  )}
              </strong>
              {isAverageOnlyTariff(res.tariff_source) && (
                <span
                  className="ml-2 rounded-full border border-[var(--warn,#b45309)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--warn,#b45309)]"
                  title="No product-level tariff schedule is on file for this destination, so the duty is the country's overall average. Confirm the exact rate before quoting."
                >
                  Country average only
                </span>
              )}
            </span>
            <span>
              FX reference:{" "}
              <strong className="font-medium text-[var(--ink)]">
                {formatShortDate(res.fx_rate_as_of)} ({currency})
              </strong>
            </span>
          </div>

          {res.warnings.length > 0 && (
            <div className="mt-3 space-y-1.5 rounded-xl border border-[#E8A33D]/40 bg-[#E8A33D]/10 p-3 text-[12px] text-[var(--ink)]">
              {res.warnings.map((w, idx) => (
                <div key={idx}>• {w}</div>
              ))}
            </div>
          )}
        </Panel>
      )}

      {/* Side-by-side Incoterms Comparison & Multi-Destination Ranking */}
      {scenariosQuery.data && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <Panel
              title="Incoterm scenario comparison"
              subtitle={`EXW vs FOB vs CIF vs DDP for ${parsedQty.toLocaleString()} units → ${destination}`}
            >
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {scenariosQuery.data.incoterm_scenarios.map((sc) => {
                  const active = sc.incoterm === incoterm;
                  return (
                    <button
                      key={sc.incoterm}
                      type="button"
                      onClick={() => setIncoterm(sc.incoterm)}
                      className={`rounded-xl border p-3.5 text-left transition ${
                        active
                          ? "border-[var(--brand)] bg-[var(--brand-soft)]"
                          : "border-[var(--line)] bg-[var(--surface-2)]/40 hover:border-[var(--brand)]/50"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-serif text-[15px] font-semibold text-[var(--ink)]">
                          {sc.incoterm}
                        </span>
                        <Badge tone={active ? "blue" : "neutral"}>
                          {active ? "Active" : "Switch"}
                        </Badge>
                      </div>
                      <div className="mt-2 space-y-1 text-[12px]">
                        <div className="flex justify-between">
                          <span className="text-[var(--muted)]">Seller quote:</span>
                          <span className="num font-semibold text-[var(--ink)]">
                            {formatMoney(sc.quoted_total_usd, currency, fxRates)}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--muted)]">Buyer landed (excl. VAT):</span>
                          <span className="num font-semibold text-[var(--brand)]">
                            {formatMoney(sc.landed_total_usd, currency, fxRates)}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--muted)]">Recoverable VAT cash flow:</span>
                          <span className="num text-[var(--muted)]">
                            {formatMoney(sc.recoverable_vat_usd, currency, fxRates)}
                          </span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </Panel>
          </div>

          <div className="lg:col-span-6">
            <Panel
              title="Multi-destination landed ranking"
              subtitle={`Fast corridor comparison for HS ${hsCode} under ${incoterm} (${currency})`}
            >
              <div className="space-y-2">
                {scenariosQuery.data.destination_ranking.map((d) => {
                  const selected = d.iso2 === destination;
                  return (
                    <div
                      key={d.iso2}
                      className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-[12.5px] transition ${
                        selected
                          ? "border-[var(--brand)] bg-[var(--brand-soft)]"
                          : "border-[var(--line)] bg-[var(--surface)]"
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <span className="text-[18px]">{d.flag}</span>
                        <div>
                          <div className="font-semibold text-[var(--ink)]">{d.name}</div>
                          <div className="text-[11px] text-[var(--muted)]">
                            Duty {d.duty_pct}% · {d.agreement}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="text-right">
                          <div className="num font-semibold text-[var(--ink)]">
                            {formatMoney(d.landed_per_unit_usd, currency, fxRates)} / unit
                          </div>
                          <div className="num text-[11px] text-[var(--muted)]">
                            Spread {d.spread_pct.toFixed(1)}%
                          </div>
                        </div>
                        <Button
                          size="sm"
                          variant={selected ? "primary" : "ghost"}
                          onClick={() => setDestCountry(d.iso2)}
                        >
                          {selected ? "Selected" : "Simulate"}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
