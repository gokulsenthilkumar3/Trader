"""Replace placeholder country reference values with sourced ones, and record where each came from.

    uv run python -m scripts.ingest_country_reference            # fetch every source and update the database
    uv run python -m scripts.ingest_country_reference --dry-run  # show what would change

Before this, most countries carried invented defaults: 15% VAT, a 6% average tariff, 34% import share, USD as the
currency and an entry-ease score from four income buckets. Sources used here:

* VAT/GST standard rate: vatestimator.com open rates API (free with attribution). Every row names the national tax
  authority and its official page; cross-checked against an independent CC BY file (40 countries, no disagreement)
  and the EU member-state list (27 of 27 agree).
* MFN simple-mean tariff and imports as % of GDP: World Bank WDI (CC BY 4.0), latest non-empty year. The MFN mean is used, not the
  "applied" mean: that one nets off preferential rates and understates the duty for an exporter with no trade deal.
* Customs clearance efficiency: World Bank Logistics Performance Index 2023 (CC BY 4.0), rescaled 1-5 -> 0-100, used as
  the entry-ease score.
* Currency and region for territories: mledoze/countries (ODbL); exchange rate from the existing fx_rates table.

A value without an entry in `countries.field_sources` is an unverified placeholder; landed cost says so.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import date

from app.db.database import Base, SessionLocal, engine
from app.db.models import Country, DataSource, FxRate

VAT_URL = "https://vatestimator.com/api/v1/rates.json"
COUNTRIES_URL = "https://raw.githubusercontent.com/mledoze/countries/master/dist/countries.json"
WB_URL = "https://api.worldbank.org/v2/country/all/indicator/{ind}?format=json&per_page=20000&mrnev=1"
# MFN (not "applied") simple mean: the applied mean already nets off preferences and understates the duty for an exporter with no trade deal
WB_TARIFF, WB_IMPORTS, WB_LPI_CUSTOMS = "TM.TAX.MRCH.SM.FN.ZS", "NE.IMP.GNFS.ZS", "LP.LPI.CUST.XQ"
LPI_YEAR_NOTE = "World Bank Logistics Performance Index (customs clearance efficiency)"

# Countries whose VAT source publishes no single rate. The value is an indicative rate and says so.
VAT_NOTES = {
    "US": (0.0, "No federal VAT: the US levies state sales tax, which is not charged at import", ""),
    "BR": (17.0, "Receita Federal do Brasil: ICMS varies by state (17-23%); 17% is indicative", "https://www.gov.br/receitafederal/pt-br"),
    "HK": (0.0, "No VAT, GST or general sales tax in Hong Kong (excise duties only on tobacco, liquor and fuel)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "MO": (0.0, "No VAT or general sales tax in Macau", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "BN": (0.0, "No VAT or sales tax in Brunei", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "KW": (0.0, "Kuwait has signed the GCC VAT framework but has not enacted or implemented VAT", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "QA": (0.0, "Qatar passed VAT legislation in 2018 but has not implemented it; recheck when it starts", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    # PwC Worldwide Tax Summaries quick chart (reviewed 2024-2026); fills countries the main source lacks
    "BO": (13.0, "PwC Worldwide Tax Summaries: Bolivia standard VAT rate (reviewed Dec 2026)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "TD": (18.0, "PwC Worldwide Tax Summaries: Chad standard VAT rate (reviewed Aug 2024)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "VE": (16.0, "PwC Worldwide Tax Summaries: Venezuela standard VAT rate (reviewed Sep 2026)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "CG": (18.9, "PwC Worldwide Tax Summaries: Republic of the Congo 18% VAT plus a 5% surtax on the VAT (18.9% effective)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "GG": (0.0, "PwC Worldwide Tax Summaries: Guernsey has no VAT or GST", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "LR": (13.0, "PwC Worldwide Tax Summaries: Liberia 13% GST, replaced by a 15% VAT on 1 January 2027 (recheck after that date)", "https://taxsummaries.pwc.com/quick-charts/value-added-tax-vat-rates"),
    "MY": (10.0, "Royal Malaysian Customs: Malaysia has no VAT; sales tax is 10% on most imported goods (5% on some)", "https://www.customs.gov.my"),
}

# mledoze `subregion` -> the World Bank region names already used in this database
REGION_BY_SUBREGION = {
    "Northern Europe": "Europe & Central Asia", "Western Europe": "Europe & Central Asia", "Southern Europe": "Europe & Central Asia",
    "Eastern Europe": "Europe & Central Asia", "Central Asia": "Europe & Central Asia",
    "Caribbean": "Latin America & Caribbean", "Central America": "Latin America & Caribbean", "South America": "Latin America & Caribbean",
    "Northern America": "North America",
    "Eastern Asia": "East Asia & Pacific", "South-Eastern Asia": "East Asia & Pacific", "Australia and New Zealand": "East Asia & Pacific",
    "Melanesia": "East Asia & Pacific", "Micronesia": "East Asia & Pacific", "Polynesia": "East Asia & Pacific",
    "Southern Asia": "South Asia",
    "Western Asia": "Middle East, North Africa, Afghanistan & Pakistan", "Northern Africa": "Middle East, North Africa, Afghanistan & Pakistan",
    "Eastern Africa": "Sub-Saharan Africa", "Middle Africa": "Sub-Saharan Africa", "Southern Africa": "Sub-Saharan Africa",
    "Western Africa": "Sub-Saharan Africa",
}


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "TradeBridge-reference-loader"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def parse_vat(payload: dict) -> dict[str, dict]:
    """{iso2: {rate, source, url, as_of}} for rows with a usable standard rate (blank, negative or above 40% are skipped)."""
    out: dict[str, dict] = {}
    for r in payload.get("rates", []):
        rate = r.get("standard_rate")
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 <= rate <= 40:
            continue
        out[str(r["code"]).upper()] = {"rate": float(rate), "source": r.get("source_name") or "national tax authority",
                                       "url": r.get("official_source_url") or "", "as_of": (r.get("last_verified") or "")[:10]}
    return out


def parse_wb(payload, our_iso3: set[str]) -> dict[str, tuple[float, int]]:
    """{iso3: (value, year)} from a World Bank indicator response; regional aggregates are dropped."""
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 and payload[1] else []
    out: dict[str, tuple[float, int]] = {}
    for r in rows:
        iso3, val = r.get("countryiso3code"), r.get("value")
        if iso3 in our_iso3 and val is not None:
            out[iso3] = (float(val), int(r["date"]))
    return out


def ease_from_lpi(score: float) -> float:
    """LPI customs score runs 1 (worst) to 5 (best); the app's entry-ease score runs 0 to 100."""
    return round(max(0.0, min(100.0, (score - 1.0) / 4.0 * 100.0)), 1)


def pick_currency(codes: list[str], rates: dict[str, float]) -> str | None:
    """First listed currency we hold an exchange rate for (countries list several, e.g. Panama PAB and USD)."""
    for c in codes:
        if c == "USD" or c in rates:
            return c
    return None


def region_for(country_meta: dict) -> str | None:
    return REGION_BY_SUBREGION.get(country_meta.get("subregion", ""))


def apply(db, *, vat, tariff, imports, lpi, meta_by_iso2, rates, today: str) -> dict[str, int]:
    """Write sourced values onto each country and record provenance. Returns counts of what changed."""
    n = dict.fromkeys(("vat", "tariff_mean", "imports", "entry_ease", "currency", "region"), 0)
    for c in db.query(Country).all():
        src = dict(c.field_sources or {})
        if c.iso2 in vat:
            v = vat[c.iso2]
            c.standard_vat_pct = v["rate"]
            src["standard_vat_pct"] = {"source": v["source"], "url": v["url"], "as_of": v["as_of"]}
            n["vat"] += 1
        elif c.iso2 in VAT_NOTES:
            rate, note, url = VAT_NOTES[c.iso2]
            c.standard_vat_pct = rate
            src["standard_vat_pct"] = {"source": note, "url": url, "as_of": today}
            n["vat"] += 1
        if c.iso3 in tariff:
            val, yr = tariff[c.iso3]
            c.applied_tariff_mean_pct = round(val, 2)
            src["applied_tariff_mean_pct"] = {"source": "World Bank WDI TM.TAX.MRCH.SM.FN.ZS (MFN simple mean)", "year": yr}
            n["tariff_mean"] += 1
        if c.iso3 in imports:
            val, yr = imports[c.iso3]
            c.import_gdp_pct = round(val, 1)
            src["import_gdp_pct"] = {"source": "World Bank WDI NE.IMP.GNFS.ZS", "year": yr}
            n["imports"] += 1
        if c.iso3 in lpi:
            val, yr = lpi[c.iso3]
            c.ease_of_entry_score = ease_from_lpi(val)
            src["ease_of_entry_score"] = {"source": LPI_YEAR_NOTE, "year": yr}
            n["entry_ease"] += 1
        meta = meta_by_iso2.get(c.iso2, {})
        cur = pick_currency(meta.get("currencies", []), rates)
        if cur and (cur != c.currency or "currency" not in src):
            c.currency = cur
            c.fx_to_usd = round(1.0 / rates[cur], 6) if cur != "USD" and rates.get(cur) else 1.0
            src["currency"] = {"source": "mledoze/countries (ODbL); rate from open.er-api.com", "as_of": today}
            n["currency"] += 1
        if c.region == "Global" and region_for(meta):
            c.region = region_for(meta)
            src["region"] = {"source": "UN geoscheme via mledoze/countries"}
            n["region"] += 1
        c.field_sources = src
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    Base.metadata.create_all(bind=engine)
    today = date.today().isoformat()
    with SessionLocal() as db:
        our_iso3 = {iso3 for (iso3,) in db.query(Country.iso3)}
        vat = parse_vat(get_json(VAT_URL))
        tariff = parse_wb(get_json(WB_URL.format(ind=WB_TARIFF)), our_iso3)
        imports = parse_wb(get_json(WB_URL.format(ind=WB_IMPORTS)), our_iso3)
        lpi = parse_wb(get_json(WB_URL.format(ind=WB_LPI_CUSTOMS)), our_iso3)
        meta = {m["cca2"]: {"currencies": list((m.get("currencies") or {}).keys()), "subregion": m.get("subregion", "")}
                for m in get_json(COUNTRIES_URL)}
        rates = {r.currency: r.rate_from_usd for r in db.query(FxRate) if r.rate_from_usd}
        print(f"sources: VAT {len(vat)}, tariff mean {len(tariff)}, imports {len(imports)}, LPI {len(lpi)}, FX {len(rates)} currencies")
        n = apply(db, vat=vat, tariff=tariff, imports=imports, lpi=lpi, meta_by_iso2=meta, rates=rates, today=today)
        print("updated:", n)
        if a.dry_run:
            db.rollback()
            print("dry run: nothing written")
            return
        for sid, name, lic in (("VAT_VATESTIMATOR", "VAT/GST standard rates (vatestimator.com, official-source links)", "Free to use with attribution"),
                               ("WORLD_BANK_WDI_COUNTRY_REF", "World Bank WDI and Logistics Performance Index", "CC BY 4.0")):
            if not db.query(DataSource).filter(DataSource.id == sid).first():
                db.add(DataSource(id=sid, name=name, source_type="reference", license=lic, retrieved_at=today, status="official"))
        db.query(DataSource).filter(DataSource.id.in_(["VAT_VATESTIMATOR", "WORLD_BANK_WDI_COUNTRY_REF"])).update({"retrieved_at": today})
        db.commit()
        print("written")


if __name__ == "__main__":
    main()
