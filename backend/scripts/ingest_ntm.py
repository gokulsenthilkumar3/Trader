"""Load UNCTAD TRAINS non-tariff-measure indicators (public WITS download) by importer and product sector.

    uv run python -m scripts.ingest_ntm [--dry-run]

Source: https://wits.worldbank.org/data/public/NTM/ (NTM-Indicators-Measure-Sector.zip, NTM-Trade-Frequency-Coverage-Ratio.zip).
Only the one-letter measure chapters are stored. The EU is one reporter ("EUN") and is applied to all 27 members. Data years
vary by country (2012-2017) and are recorded per row. The product-level raw data needs a WITS login and is not used.
"""
from __future__ import annotations

import argparse
import csv
import io
import urllib.request
import zipfile
from datetime import date

from app.db.database import Base, SessionLocal, engine
from app.db.models import Country, DataSource, NtmProfile
from app.services.wits import EU27

BASE = "https://wits.worldbank.org/data/public/NTM/"
INDICATORS, YEARS = "NTM-Indicators-Measure-Sector", "NTM-Trade-Frequency-Coverage-Ratio"


def fetch_csv(name: str) -> list[dict]:
    req = urllib.request.Request(BASE + name + ".zip", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, zipfile.ZipFile(io.BytesIO(r.read())) as z:
        return list(csv.DictReader(io.TextIOWrapper(z.open(name + ".csv"), encoding="utf-8-sig")))


def num(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def build(indicator_rows: list[dict], year_rows: list[dict], iso2_of: dict[str, str]) -> list[dict]:
    """One row per (importer, sector, measure letter). 'All sectors' is skipped; EUN expands to the EU27."""
    latest: dict[str, int] = {}
    for r in year_rows:
        if r.get("TradeFlow") == "Import" and (r.get("year") or "").isdigit():
            latest[r["CountryISO3"]] = max(latest.get(r["CountryISO3"], 0), int(r["year"]))
    out = []
    for r in indicator_rows:
        code, sector = r["NTMCode"], r["Sector"]
        if len(code) != 1 or sector == "All sectors":
            continue
        iso3 = r["ReporterIS03"]
        targets = sorted(EU27) if iso3 == "EUN" else [iso2_of[iso3]] if iso3 in iso2_of else []
        for iso2 in targets:
            out.append({"importer_iso2": iso2, "sector": sector, "ntm_code": code, "frequency_pct": num(r["NTM Frequency ratio"]),
                        "coverage_pct": num(r["NTM Coverage ratio"]), "affected_products": int(num(r["NTM affected product - count"]) or 0),
                        "data_year": latest.get(iso3)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        iso2_of = {c.iso3: c.iso2 for c in db.query(Country)}
        rows = build(fetch_csv(INDICATORS), fetch_csv(YEARS), iso2_of)
        print(f"{len(rows)} profile rows for {len({r['importer_iso2'] for r in rows})} importers")
        if a.dry_run:
            return
        db.query(NtmProfile).delete()
        db.bulk_insert_mappings(NtmProfile, rows)
        today = date.today().isoformat()
        if not db.query(DataSource).filter(DataSource.id == "UNCTAD_TRAINS_NTM").first():
            db.add(DataSource(id="UNCTAD_TRAINS_NTM", name="UNCTAD TRAINS non-tariff measures (via WITS public download)", source_type="reference",
                              license="WITS terms of use (free, attribution)", retrieved_at=today, status="official"))
        db.query(DataSource).filter(DataSource.id == "UNCTAD_TRAINS_NTM").update({"retrieved_at": today})
        db.commit()
        print("written")


if __name__ == "__main__":
    main()
