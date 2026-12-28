"""Load CEPII BACI (reconciled UN Comtrade) bilateral trade for ALL countries and ALL HS6 codes. No API key needed.

Usage (from backend/):
    uv run python -m scripts.ingest_baci --zip path/to/BACI_HS22_V202601.zip [--years 2022 2023 2024] [--min-bilateral-kusd 100]

Download: https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37 (free; cite CEPII BACI, Gaulier & Zignago 2010).
Writes:
  - trade_observations: world-total IMPORT and EXPORT per country x HS6 x year (value, weight, YoY, supplier HHI)
  - bilateral_trade_flows: exporter -> importer flows >= the threshold, for ranking by origin
Existing rows from other sources (e.g. Comtrade with unit quantities) are never overwritten.
"""
import argparse
import csv
from datetime import datetime, timezone
import io
import sys
import zipfile

from sqlalchemy import delete, insert

from app.db.database import Base, SessionLocal, engine
from app.db.models import BilateralTradeFlow, Country, DataSource, HSCode, TradeObservation

SOURCE_ID = "CEPII_BACI"
BATCH = 20_000


# BACI/Comtrade code -> ISO2 where the source file cannot say. 490 "Other Asia, nes" is how UN Comtrade carries Taiwan
# (the UN does not take reports from it), so BACI's mirror-reconciled flows under 490 are Taiwan's.
CODE_OVERRIDES = {"490": "TW"}


def map_country_codes(rows, iso3_of: dict[str, str]) -> dict[str, str]:
    """BACI numeric country code -> our ISO2. `iso3_of` is {our iso2: iso3}.

    CEPII's file has a blank country_iso2 for Namibia (its "NA" was read as "not available" upstream), so a blank ISO2
    falls back to the ISO3 code. Without that Namibia silently drops out of every trade table.
    """
    by_iso3 = {v: k for k, v in iso3_of.items() if v}
    out: dict[str, str] = {}
    for r in rows:
        iso = (r.get("country_iso2") or "").strip() or by_iso3.get((r.get("country_iso3") or "").strip(), "")
        iso = CODE_OVERRIDES.get(r["country_code"], iso)
        if iso in iso3_of:
            out[r["country_code"]] = iso
    return out


def _f(x: str) -> float:
    try:
        return float(x)
    except ValueError:
        return 0.0


def run(zip_path: str, years: list[int], min_bilateral_kusd: float) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    zf = zipfile.ZipFile(zip_path)
    names = {n.split("/")[-1]: n for n in zf.namelist()}

    # --- reference: countries and products
    iso3_of = {c.iso2: c.iso3 for c in db.query(Country.iso2, Country.iso3)}
    with zf.open(next(n for k, n in names.items() if k.startswith("country_codes"))) as f:
        num_to_iso = map_country_codes(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")), iso3_of)
    print(f"{len(num_to_iso)} BACI countries map to our country table")

    existing_hs = {h[0] for h in db.query(HSCode.code)}
    new_hs = []
    with zf.open(next(n for k, n in names.items() if k.startswith("product_codes"))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")):
            code = r["code"].zfill(6)
            if code not in existing_hs:
                ch = code[:2]
                new_hs.append(dict(code=code, revision="HS2022", chapter=ch, chapter_title=f"HS chapter {ch}",
                                   heading=code[:4], title=r["description"][:400], sector=f"HS chapter {ch}"))
    if new_hs:
        db.execute(insert(HSCode), new_hs)
        db.commit()
    print(f"Added {len(new_hs)} HS2022 codes (total {len(existing_hs) + len(new_hs)})")

    if not db.query(DataSource).filter(DataSource.id == SOURCE_ID).first():
        db.add(DataSource(id=SOURCE_ID, name="CEPII BACI (reconciled UN Comtrade)", source_type="trade_flows",
                          license="CEPII open licence; cite Gaulier & Zignago (2010)", retrieved_at=now_iso, status="official"))
        db.commit()

    prev_imp: dict[tuple[str, str], float] = {}
    prev_exp: dict[tuple[str, str], float] = {}

    for year in sorted(years):
        csv_name = next((n for k, n in names.items() if f"_Y{year}_" in k), None)
        if not csv_name:
            print(f"Year {year} not in archive, skipping")
            continue
        period = str(year)
        print(f"== {year}: reading {csv_name}")
        imp = {}   # (importer, hs) -> [value_kusd, weight_t, sumsq]
        exp = {}   # (exporter, hs) -> [value_kusd, weight_t]
        have_obs = {
            (r[0], r[1], r[2])
            for r in db.query(TradeObservation.reporter_iso2, TradeObservation.flow, TradeObservation.hs_code)
            .filter(TradeObservation.period == period, TradeObservation.is_active.is_(True))
        }
        db.execute(delete(BilateralTradeFlow).where(BilateralTradeFlow.source_id == SOURCE_ID,
                                                    BilateralTradeFlow.period == period))
        db.commit()

        bilateral_batch, n_bilateral, n_rows = [], 0, 0
        with zf.open(csv_name) as f:
            rd = csv.reader(io.TextIOWrapper(f, encoding="utf-8"))
            next(rd)
            for t, i, j, k, v, q in rd:
                n_rows += 1
                ex, im = num_to_iso.get(i), num_to_iso.get(j)
                val, wt = _f(v), _f(q)
                if im:
                    a = imp.setdefault((im, k), [0.0, 0.0, 0.0])
                    a[0] += val; a[1] += wt; a[2] += val * val
                if ex:
                    b = exp.setdefault((ex, k), [0.0, 0.0])
                    b[0] += val; b[1] += wt
                if ex and im and val >= min_bilateral_kusd:
                    bilateral_batch.append(dict(
                        reporter_iso2=im, partner_iso2=ex, hs_code=k, period=period, trade_value_usd=val * 1000.0,
                        has_trade=True, net_weight_kg=wt * 1000.0, quantity=0.0, version=100, is_active=True,
                        source_id=SOURCE_ID, retrieved_at=now_iso))
                    if len(bilateral_batch) >= BATCH:
                        db.execute(insert(BilateralTradeFlow), bilateral_batch)
                        n_bilateral += len(bilateral_batch); bilateral_batch = []
        if bilateral_batch:
            db.execute(insert(BilateralTradeFlow), bilateral_batch)
            n_bilateral += len(bilateral_batch)
        db.commit()
        print(f"   {n_rows:,} source rows -> {n_bilateral:,} bilateral rows stored")

        obs_batch, n_obs = [], 0
        def flush():
            nonlocal obs_batch, n_obs
            if obs_batch:
                db.execute(insert(TradeObservation), obs_batch)
                n_obs += len(obs_batch); obs_batch = []
        for flow, agg, prev in (("IMPORT", imp, prev_imp), ("EXPORT", exp, prev_exp)):
            for (iso, hs), vals in agg.items():
                if (iso, flow, hs) in have_obs or vals[0] <= 0:
                    continue
                hhi = (vals[2] / (vals[0] ** 2)) if flow == "IMPORT" and vals[0] > 0 else 0.25
                p = prev.get((iso, hs))
                obs_batch.append(dict(
                    reporter_iso2=iso, partner_iso2="WLD", flow=flow, hs_code=hs, classification_version="HS2022",
                    period=period, trade_value_usd=vals[0] * 1000.0, net_weight_kg=vals[1] * 1000.0, quantity=0.0,
                    quantity_unit="kg", yoy_growth_pct=round((vals[0] - p) / p * 100.0, 1) if p else 0.0,
                    supplier_concentration_hhi=round(min(1.0, hhi), 4), version=1, is_active=True,
                    data_status="official", source="CEPII_BACI", source_id=SOURCE_ID, source_updated_at=now_iso))
                if len(obs_batch) >= BATCH:
                    flush()
        flush()
        db.commit()
        print(f"   {n_obs:,} country x product observations stored")
        prev_imp = {k: v[0] for k, v in imp.items()}
        prev_exp = {k: v[0] for k, v in exp.items()}

    db.close()
    print("BACI ingestion complete")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--years", nargs="+", type=int, default=[2022, 2023, 2024])
    ap.add_argument("--min-bilateral-kusd", type=float, default=100.0)
    a = ap.parse_args()
    run(a.zip, a.years, a.min_bilateral_kusd)
    sys.exit(0)
