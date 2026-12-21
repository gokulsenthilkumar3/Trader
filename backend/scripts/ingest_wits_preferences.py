"""Discover which partners each importer grants preferential tariffs to (FTAs, customs unions, GSP...) from WITS.

Usage (from backend/):  uv run python -m scripts.ingest_wits_preferences [--only IN US ...]

For every reporting country we query a basket of sentinel HS6 lines for ALL partners at once
(`A.<reporter>..<hs6>.reported`) and record partners whose rate is flagged preferential (PREF).
A partner is listed with how many of the sampled lines carry a preference, so users see breadth, not just yes/no.
"""
import argparse
from datetime import datetime, timezone

from sqlalchemy import delete, insert

from app.db.database import Base, SessionLocal, engine
from app.db.models import Country, PreferentialPartner
from app.services import wits

SENTINELS = ["100630", "870323", "610910", "030617", "520100", "300490", "721049", "850152"]


def run(only: list[str] | None) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    countries = {c.iso2: c for c in db.query(Country)}
    code_to_iso: dict[str, str] = {}
    for iso, c in countries.items():
        if c.m49_code:
            code_to_iso[wits.wits_code(iso, c.m49_code)] = iso
    targets: dict[str, list[str]] = {}
    for iso, c in countries.items():
        if only and iso not in only:
            continue
        if iso in wits.EU27:
            targets.setdefault(wits.EU_REPORTER, []).append(iso)
        elif c.m49_code:
            targets.setdefault(wits.wits_code(iso, c.m49_code), []).append(iso)

    for n, (reporter, isos) in enumerate(sorted(targets.items()), 1):
        counts: dict[str, int] = {}
        sampled = 0
        year = None
        for hs in SENTINELS:
            try:
                # preferential observations lag MFN by years, so look across a window
                obs = wits.fetch(reporter, partner="", product=hs, measure="reported", start=2019, end=2023)
            except Exception as exc:
                print(f"  {reporter} {hs}: {exc}", flush=True)
                continue
            if not obs:
                continue
            sampled += 1
            year = max(year or 0, max(o.year for o in obs))
            for o in obs:
                if o.tariff_type == "PREF" and o.partner in code_to_iso:
                    counts[code_to_iso[o.partner]] = counts.get(code_to_iso[o.partner], 0) + 1
        if not sampled:
            print(f"[{n}/{len(targets)}] reporter {reporter} {isos[:3]}: no data", flush=True)
            continue
        db.execute(delete(PreferentialPartner).where(PreferentialPartner.importer_iso2.in_(isos)))
        rows = [
            {"importer_iso2": imp, "partner_iso2": p, "sample_products_with_preference": k, "sample_size": sampled,
             "year": year, "retrieved_at": now}
            for imp in isos for p, k in counts.items() if p != imp
        ]
        if rows:
            db.execute(insert(PreferentialPartner), rows)
        db.commit()
        print(f"[{n}/{len(targets)}] reporter {reporter} {isos[:3]}: {len(counts)} preferential partners "
              f"({sampled} sentinel lines, {year})", flush=True)
    db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    run(a.only)
