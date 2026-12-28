"""Replace legacy UN Comtrade world-total rows with CEPII BACI figures (one-off cleanup).

Why: the first ingestion wrote Comtrade world aggregates with (a) quantities that Comtrade itself had imputed at a flat
unit value (three countries all showed $937.22/unit), (b) hard-coded supplier-concentration and growth placeholders.
BACI has real partner-level data for every one of those (reporter, flow, HS6, year) cells in 2022-2024, so those rows are
recomputed in place; rows for years BACI does not cover (2021) are deactivated rather than left carrying placeholders.

Usage (from backend/):  uv run python -m scripts.reconcile_comtrade_world_rows --zip path/to/BACI_HS22_V202601.zip
"""
import argparse
import csv
import io
import zipfile

from sqlalchemy import update

from app.db.database import SessionLocal
from app.db.models import Country, TradeObservation

LEGACY = "UN_COMTRADE_API"


def run(zip_path: str, years: list[int]) -> None:
    db = SessionLocal()
    legacy = (
        db.query(TradeObservation)
        .filter(TradeObservation.source_id == LEGACY, TradeObservation.partner_iso2 == "WLD", TradeObservation.is_active.is_(True))
        .all()
    )
    print(f"{len(legacy)} legacy Comtrade world rows")
    by_period: dict[str, list[TradeObservation]] = {}
    for r in legacy:
        by_period.setdefault(r.period, []).append(r)

    zf = zipfile.ZipFile(zip_path)
    names = {n.split("/")[-1]: n for n in zf.namelist()}
    our_iso = {c.iso2 for c in db.query(Country.iso2)}
    num_to_iso = {}
    with zf.open(next(n for k, n in names.items() if k.startswith("country_codes"))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")):
            if r["country_iso2"] in our_iso:
                num_to_iso[r["country_code"]] = r["country_iso2"]

    replaced = deactivated = 0
    prev_vals: dict[tuple[str, str, str], float] = {}
    for period in sorted(by_period):
        rows = by_period[period]
        year = int(period)
        if year not in years:
            for r in rows:
                r.is_active = False
            deactivated += len(rows)
            continue
        want_imp = {(r.reporter_iso2, r.hs_code) for r in rows if r.flow == "IMPORT"}
        want_exp = {(r.reporter_iso2, r.hs_code) for r in rows if r.flow == "EXPORT"}
        hs_needed = {h for _, h in want_imp | want_exp}
        imp, exp = {}, {}
        csv_name = next(n for k, n in names.items() if f"_Y{year}_" in k)
        print(f"== {year}: scanning {csv_name} for {len(hs_needed)} HS codes", flush=True)
        with zf.open(csv_name) as f:
            rd = csv.reader(io.TextIOWrapper(f, encoding="utf-8"))
            next(rd)
            for t, i, j, k, v, q in rd:
                if k not in hs_needed:
                    continue
                try:
                    val, wt = float(v), float(q)
                except ValueError:
                    continue
                ex, im = num_to_iso.get(i), num_to_iso.get(j)
                if im and (im, k) in want_imp:
                    a = imp.setdefault((im, k), [0.0, 0.0, 0.0]); a[0] += val; a[1] += wt; a[2] += val * val
                if ex and (ex, k) in want_exp:
                    b = exp.setdefault((ex, k), [0.0, 0.0]); b[0] += val; b[1] += wt
        for r in rows:
            vals = (imp if r.flow == "IMPORT" else exp).get((r.reporter_iso2, r.hs_code))
            if not vals or vals[0] <= 0:
                r.is_active = False  # BACI has no flow here; do not keep the placeholder-laden row
                deactivated += 1
                continue
            r.trade_value_usd = vals[0] * 1000.0
            r.net_weight_kg = vals[1] * 1000.0
            r.quantity, r.quantity_unit = 0.0, "kg"
            if r.flow == "IMPORT":
                r.supplier_concentration_hhi = round(min(1.0, vals[2] / (vals[0] ** 2)), 4)
            prev = prev_vals.get((r.reporter_iso2, r.flow, r.hs_code))
            r.yoy_growth_pct = round((vals[0] - prev) / prev * 100.0, 1) if prev else 0.0
            prev_vals[(r.reporter_iso2, r.flow, r.hs_code)] = vals[0]
            r.source, r.source_id, r.data_status = "CEPII_BACI", "CEPII_BACI", "official"
            replaced += 1
        db.commit()
    print(f"replaced {replaced}, deactivated {deactivated}")
    db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--years", nargs="*", type=int, default=[2022, 2023, 2024])
    a = ap.parse_args()
    run(a.zip, a.years)
