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

SENTINELS = ["870323", "610910", "030617", "300490", "850152"]
YEARS = (2021, 2020)  # preferential observations stop around 2021; multi-year wildcard calls are rejected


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
            obs = []
            for y in YEARS:
                try:
                    obs += wits.fetch(reporter, partner="", product=hs, measure="reported", start=y, end=y)
                except Exception as exc:
                    print(f"  {reporter} {hs} {y}: {exc}", flush=True)
            if not obs:
                continue
            sampled += 1
            year = max(year or 0, max(o.year for o in obs))
            prefs = {code_to_iso[o.partner] for o in obs if o.tariff_type == "PREF" and o.partner in code_to_iso}
            for p_iso in prefs:  # count each partner once per product, across both years
                counts[p_iso] = counts.get(p_iso, 0) + 1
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
