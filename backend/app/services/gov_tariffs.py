"""Preferential duties straight from two national tariff authorities that publish keyless APIs.

* United Kingdom: UK Trade Tariff (trade-tariff.service.gov.uk) - "Tariff preference" measures for the exporter's country.
* United States: Harmonized Tariff Schedule (hts.usitc.gov) - "special" column programmes that name the exporter's country.

World Bank WITS/TRAINS has no preference data for these importers for recent years, so these official sources replace it
for GB and US. Only ad-valorem duties are used; lines with specific or compound duties are skipped and said so.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import date

import httpx

UK_BASE = "https://www.trade-tariff.service.gov.uk/api/v2"
US_BASE = "https://hts.usitc.gov/reststop"
TIMEOUT = 8.0  # per request
BUDGET_SEC = 12.0  # for the whole lookup: a slow government API must not hang a landed-cost request
MAX_UK_LEAVES = 10

# US special-programme codes that name specific countries (a conservative subset: GSP/AGOA/CBERA lists are not modelled).
US_PROGRAMS: dict[str, set[str]] = {
    "AU": {"AU"}, "BH": {"BH"}, "CL": {"CL"}, "CO": {"CO"}, "IL": {"IL"}, "JO": {"JO"}, "KR": {"KR"}, "MA": {"MA"},
    "OM": {"OM"}, "PA": {"PA"}, "PE": {"PE"}, "SG": {"SG"},
    "MX": {"S", "S+"}, "CA": {"S", "S+"},  # USMCA
    "CR": {"P", "P+"}, "DO": {"P", "P+"}, "SV": {"P", "P+"}, "GT": {"P", "P+"}, "HN": {"P", "P+"}, "NI": {"P", "P+"},  # CAFTA-DR
}


@dataclass
class GovObs:
    year: int
    tariff_type: str  # PREF | MFN
    avg: float
    min: float
    max: float
    source_id: str
    lines: int
    notes: str | None = None  # US: chapter 99 provisions cited by the HTS footnotes (additional duties are NOT added)


def _get(url: str, params: dict | None = None) -> dict | list:
    r = httpx.get(url, params=params, timeout=TIMEOUT, headers={"Accept": "application/json"})
    r.raise_for_status()
    return r.json()


def _pct(text: str | None) -> float | None:
    """'Free' -> 0, '3.7%' / '3.70 %' -> 3.7; anything compound or specific -> None."""
    if text is None:
        return None
    t = re.sub(r"<[^>]+>", "", str(text)).strip()
    if t.lower() == "free":
        return 0.0
    m = re.fullmatch(r"([\d.]+)\s*%", t)
    return float(m.group(1)) if m else None


def _summ(values: list[float]) -> tuple[float, float, float]:
    return round(sum(values) / len(values), 2), min(values), max(values)


# ---- United States ---------------------------------------------------------------------------------------------
def parse_us(lines: list[dict], hs6: str, exporter: str) -> GovObs | None:
    """MFN ('general') and, if the exporter is named in a special programme, the preferential rate per HS6 line."""
    codes = US_PROGRAMS.get(exporter.upper(), set())
    prefix = f"{hs6[:4]}.{hs6[4:6]}"
    mfn: list[float] = []
    pref: list[float] = []
    refs: set[str] = set()
    for ln in lines:
        if not str(ln.get("htsno", "")).startswith(prefix):
            continue
        for fn in ln.get("footnotes") or []:
            refs.update(re.findall(r"\b9903\.\d{2}\.\d{2}\b", str(fn.get("value", ""))))
        g = _pct(ln.get("general"))
        if g is None:
            continue
        mfn.append(g)
        rate = g
        for r, grp in re.findall(r"(Free|[\d.]+%)\s*\(([^)]*)\)", ln.get("special") or ""):
            if codes & {c.strip() for c in grp.split(",")}:
                rate = min(rate, _pct(r) if _pct(r) is not None else rate)
        pref.append(rate)
    if not mfn:
        return None
    use_pref = bool(codes) and min(pref) < max(mfn) and pref != mfn
    vals = pref if use_pref else mfn
    a, lo, hi = _summ(vals)
    notes = ", ".join(sorted(refs)[:8])[:255] or None
    return GovObs(date.today().year, "PREF" if use_pref else "MFN", a, lo, hi, "US_HTS_USITC", len(vals), notes)


def fetch_us(hs6: str, exporter: str) -> GovObs | None:
    data = _get(f"{US_BASE}/search", {"keyword": f"{hs6[:4]}.{hs6[4:6]}"})
    return parse_us(data if isinstance(data, list) else [], hs6, exporter)


# ---- United Kingdom --------------------------------------------------------------------------------------------
def parse_uk_commodity(doc: dict) -> tuple[float | None, float | None]:
    """(third-country duty %, tariff-preference duty %) from one commodity document filtered to an exporter."""
    inc = doc.get("included", [])
    exprs = {x["id"]: x["attributes"].get("base") for x in inc if x["type"] == "duty_expression"}
    mfn = pref = None
    for m in (x for x in inc if x["type"] == "measure"):
        mt = ((m.get("relationships", {}).get("measure_type") or {}).get("data") or {}).get("id")
        de = ((m.get("relationships", {}).get("duty_expression") or {}).get("data") or {}).get("id")
        val = _pct(exprs.get(de))
        if mt == "103" and val is not None:
            mfn = val
        elif mt == "142" and val is not None:
            pref = val if pref is None else min(pref, val)
    return mfn, pref


def fetch_uk(hs6: str, exporter: str) -> GovObs | None:
    deadline = time.monotonic() + BUDGET_SEC
    heading = _get(f"{UK_BASE}/headings/{hs6[:4]}")
    leaves = sorted({x["attributes"]["goods_nomenclature_item_id"] for x in heading.get("included", [])
                     if x["type"] == "commodity" and x["attributes"].get("leaf")
                     and x["attributes"]["goods_nomenclature_item_id"].startswith(hs6)})[:MAX_UK_LEAVES]
    mfns: list[float] = []
    prefs: list[float] = []
    for code in leaves:
        if time.monotonic() > deadline:
            break  # use the lines read so far
        try:
            mfn, pref = parse_uk_commodity(_get(f"{UK_BASE}/commodities/{code}", {"filter[geographical_area_id]": exporter.upper()}))
        except httpx.HTTPStatusError:
            continue
        if mfn is None:
            continue
        mfns.append(mfn)
        prefs.append(min(mfn, pref) if pref is not None else mfn)
    if not mfns:
        return None
    use_pref = prefs != mfns
    a, lo, hi = _summ(prefs if use_pref else mfns)
    return GovObs(date.today().year, "PREF" if use_pref else "MFN", a, lo, hi, "UK_TRADE_TARIFF", len(mfns))


def fetch(importer: str, exporter: str, hs6: str) -> GovObs | None:
    """None when the importer has no government adapter or the service is unreachable (caller falls back to WITS)."""
    try:
        if importer == "GB":
            return fetch_uk(hs6, exporter)
        if importer == "US":
            return fetch_us(hs6, exporter)
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    return None
