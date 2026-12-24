export function formatMoney(
  valueUsd: number,
  currency = "USD",
  rates?: Record<string, number>,
  compact = false
): string {
  const cur = (currency || "USD").toUpperCase();
  const rate = cur === "USD" ? 1 : rates?.[cur] ?? 1;
  const converted = valueUsd * rate;

  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: cur,
      notation: compact ? "compact" : "standard",
      maximumFractionDigits: compact ? 2 : Math.abs(converted) >= 1000 ? 0 : 2,
    }).format(converted);
  } catch {
    return `${cur}${converted.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
  }
}

export function formatConvertedAmount(
  convertedAmount: number,
  currency = "USD",
  compact = false
): string {
  const cur = (currency || "USD").toUpperCase();
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: cur,
      notation: compact ? "compact" : "standard",
      maximumFractionDigits: compact ? 2 : Math.abs(convertedAmount) >= 1000 ? 0 : 2,
    }).format(convertedAmount);
  } catch {
    return `${cur}${convertedAmount.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
  }
}

export function formatPct(val: number, withArrow = true): string {
  const abs = Math.abs(val).toFixed(1);
  if (!withArrow) return `${val.toFixed(1)}%`;
  return `${val >= 0 ? "▲" : "▼"}${abs}%`;
}

const SOURCE_LABELS: Record<string, string> = {
  UN_COMTRADE_LIVE_V1: "UN Comtrade Official Trade Statistics",
  UN_COMTRADE_LIVE_API: "UN Comtrade Public Preview API",
  WTO_INDIA_FTA_SCHEDULES: "WTO / DGFT India FTA & MFN Tariff Schedules",
  WORLD_BANK_WDI_MACRO: "World Bank WDI & Macro Indicators",
  FRANKFURTER_ECB_FX: "ECB / Frankfurter Live Exchange Rates",
  EU_TARIC_CBAM_2026: "EU TARIC & CBAM Statutory Regulation",
  MARKET_FREIGHT_INDEX_2026: "Global Sea & Air Freight Index",
  REST_COUNTRIES_ISO3166: "REST Countries ISO-3166 Reference",
  NONE: "Not provided",
};

const STATUS_LABELS: Record<string, string> = {
  LIVE_INGESTED_OFFICIAL: "official",
  official: "official",
  ESTIMATED: "reference",
  estimated: "reference",
  REFERENCE: "reference",
};

export function formatShortDate(iso?: string | null): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso.slice(0, 10);
  return dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function formatProvenance(
  sourceLabel?: string | null,
  rawSource?: string | null,
  status?: string | null,
  retrievedAt?: string | null
): string {
  if (sourceLabel && sourceLabel.trim()) return sourceLabel;
  const baseName =
    (rawSource && SOURCE_LABELS[rawSource]) ||
    (rawSource
      ? rawSource
          .replace(/_/g, " ")
          .toLowerCase()
          .replace(/\b\w/g, (c) => c.toUpperCase())
      : "Official Trade Registry");
  const cleanStatus = (status && STATUS_LABELS[status]) || (status ? status.replace(/_/g, " ").toLowerCase() : "official");
  const dt = formatShortDate(retrievedAt);
  return dt ? `${baseName} · ${cleanStatus}, retrieved ${dt}` : `${baseName} · ${cleanStatus}`;
}

/** True when the duty is the importing country's overall average rather than a rate for this product (no HS6 schedule on file). */
export function isAverageOnlyTariff(tariffSource?: string | null): boolean {
  return tariffSource === "WORLD_BANK_WDI_APPLIED_MEAN";
}

export type FieldSources = Record<string, { source?: string; url?: string; as_of?: string; year?: number }> | null | undefined;

/** Plain-language provenance of one country reference value; an absent entry is an unverified placeholder. */
export function fieldSourceLabel(sources: FieldSources, field: string): { verified: boolean; text: string } {
  const s = sources?.[field];
  if (!s?.source) return { verified: false, text: "Unverified placeholder" };
  const when = s.as_of ?? (s.year ? String(s.year) : "");
  return { verified: true, text: when ? `${s.source} (${when})` : s.source };
}
