"""Load applied MFN tariffs (HS6, all reporting countries) from World Bank WITS/TRAINS. No API key needed.

Usage (from backend/):  uv run python -m scripts.ingest_wits_tariffs [--only IN US ...] [--refresh]

One WITS call returns a reporter's whole HS6 schedule (simple average / min / max over national tariff lines).
"Reported" ad-valorem rates take precedence; "aveestimated" fills lines with specific/compound duties.
The EU reports as 918 and its common external tariff is copied to all 27 member states.
Lane-specific preferential (FTA) rates are looked up lazily per lane, see app.services.landed_cost.
"""
import argparse
from datetime import datetime, timezone

from sqlalchemy import delete, insert

from app.db.database import Base, SessionLocal, engine
from app.db.models import Country, DataSource, HSCode, MfnTariff
from app.services import wits

SOURCE_ID = "WITS_TRAINS"


def run(only: list[str] | None, refresh: bool) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not db.query(DataSource).filter(DataSource.id == SOURCE_ID).first():
        db.add(DataSource(id=SOURCE_ID, name="World Bank WITS / UNCTAD TRAINS applied tariffs", source_type="tariffs",
                          license="World Bank Open Data (CC BY 4.0)", retrieved_at=now, status="official"))
        db.commit()
    valid_hs = {r[0] for r in db.query(HSCode.code)}
    countries = {c.iso2: c for c in db.query(Country)}
    done = {r[0] for r in db.query(MfnTariff.importer_iso2).distinct()}

    # reporter code -> list of iso2 that share it
    targets: dict[str, list[str]] = {}
    for iso2, c in countries.items():
        if only and iso2 not in only:
            continue
        if iso2 in wits.EU27:
            targets.setdefault(wits.EU_REPORTER, []).append(iso2)
        elif c.m49_code:
            targets.setdefault(wits.wits_code(iso2, c.m49_code), []).append(iso2)

    loaded = 0
    for n, (reporter, isos) in enumerate(sorted(targets.items()), 1):
        if not refresh and all(i in done for i in isos):
            continue
        try:
            reported = wits.fetch_latest(reporter, measure="reported")
            ave = wits.fetch_latest(reporter, measure="aveestimated")
        except Exception as exc:  # keep going; the run can be repeated for the failed ones
            print(f"[{n}/{len(targets)}] reporter {reporter} {isos[:3]} FAILED: {exc}", flush=True)
            continue
        rows: dict[str, tuple[wits.TariffObs, str]] = {}
        for o in ave:
            if o.partner == "000" and o.tariff_type == "MFN" and o.hs_code in valid_hs:
                rows[o.hs_code] = (o, "aveestimated")
        for o in reported:
            if o.partner == "000" and o.tariff_type == "MFN" and o.hs_code in valid_hs:
                rows[o.hs_code] = (o, "reported")
        if not rows:
            print(f"[{n}/{len(targets)}] reporter {reporter} {isos[:3]}: no MFN data", flush=True)
            continue
        db.execute(delete(MfnTariff).where(MfnTariff.importer_iso2.in_(isos)))
        batch = [
            {"importer_iso2": iso, "hs_code": hs, "year": o.year, "avg_pct": o.avg, "min_pct": o.min, "max_pct": o.max,
             "tariff_lines": o.lines, "measure": measure, "reporter_code": reporter, "source_id": SOURCE_ID,
             "retrieved_at": now}
            for iso in isos for hs, (o, measure) in rows.items()
        ]
        for i in range(0, len(batch), 20_000):
            db.execute(insert(MfnTariff), batch[i:i + 20_000])
        db.commit()
        print(f"[{n}/{len(targets)}] reporter {reporter} {isos[:3]}: {len(rows)} HS6 lines (latest year "
              f"{max(o.year for o, _ in rows.values())})", flush=True)
        loaded += 1
    if loaded and not only:
        db.query(DataSource).filter(DataSource.id == SOURCE_ID).update({"retrieved_at": now})
        db.commit()
    db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    run(a.only, a.refresh)
