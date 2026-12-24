"""Scale smoke test: load synthetic trade rows and check that the hot lookups stay fast and use their indexes.

    TRADEBRIDGE_DATABASE_URL=... uv run python -m scripts.scale_check --rows 1000000 --budget-ms 750

Works on SQLite and PostgreSQL (portable recursive CTE). Synthetic rows are prefixed hs 99xxxx / source SCALE_CHECK
and are removed at the end. Exits non-zero if a query is over budget or does not use an index.
"""
import argparse
import sys
import time

from sqlalchemy import text

from app.db import models  # noqa: F401  (registers the tables)
from app.db.database import Base, SessionLocal, engine

QUERIES = {
    "exporter-market lookup": ("SELECT partner_iso2, SUM(trade_value_usd) FROM trade_observations "
                               "WHERE hs_code = :hs AND flow = 'IMPORT' AND is_active = :t GROUP BY partner_iso2"),
    "reporter+hs series": ("SELECT period, trade_value_usd FROM trade_observations "
                           "WHERE reporter_iso2 = 'IN' AND hs_code = :hs AND flow = 'IMPORT' ORDER BY period"),
    "bilateral lookup": ("SELECT reporter_iso2, trade_value_usd FROM trade_observations "
                         "WHERE reporter_iso2 = 'IN' AND partner_iso2 = 'GB' AND hs_code = :hs"),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=200_000)
    ap.add_argument("--budget-ms", type=float, default=750.0)
    args = ap.parse_args()
    Base.metadata.create_all(bind=engine)
    pg = engine.dialect.name == "postgresql"
    true = "TRUE" if pg else "1"
    codes = 2000
    with SessionLocal() as db:
        for iso, name in (("IN", "India"), ("GB", "United Kingdom")):
            if not db.get(models.Country, iso):
                db.add(models.Country(iso2=iso, iso3=iso + "X", m49_code="9" + iso, name=name, flag_emoji="", region="x", currency="USD",
                                      fx_to_usd=1.0, standard_vat_pct=0, applied_tariff_mean_pct=0, import_gdp_pct=0, ease_of_entry_score=0,
                                      last_updated=""))
        db.commit()
        db.execute(text("DELETE FROM trade_observations WHERE source = 'SCALE_CHECK'"))
        db.execute(text("DELETE FROM hs_codes WHERE code LIKE '99%'"))
        db.add_all(models.HSCode(code=f"99{n:04d}", chapter="99", title="synthetic", sector="synthetic") for n in range(codes))
        db.commit()
        t0 = time.time()
        db.execute(text(
            f"WITH RECURSIVE s(n) AS (SELECT 0 UNION ALL SELECT n + 1 FROM s WHERE n < {args.rows - 1}) "
            "INSERT INTO trade_observations (reporter_iso2, partner_iso2, flow, hs_code, classification_version, period, trade_value_usd, "
            "net_weight_kg, quantity, quantity_unit, yoy_growth_pct, supplier_concentration_hhi, import_dependency_pct, seasonal_peak_quarter, "
            "trade_basis, version, is_active, data_status, source, source_id, source_updated_at) "
            f"SELECT CASE WHEN n % 2 = 0 THEN 'IN' ELSE 'GB' END, CASE WHEN n % 3 = 0 THEN 'GB' WHEN n % 3 = 1 THEN 'IN' ELSE 'XX' END, "
            f"'IMPORT', '99' || substr(CAST(10000 + (n % {codes}) AS TEXT), 2), 'HS2022', CAST(2015 + (n % 9) AS TEXT), 1000 + (n % 5000), 1, 1, 'u', 0, 0.25, 50, 'Q3', "
            f"'REPORTED', 1, {true}, 'official', 'SCALE_CHECK', 'SCALE_CHECK', '' FROM s"))
        db.commit()
        print(f"loaded {args.rows:,} synthetic rows in {time.time() - t0:.1f}s")
        if pg:
            db.execute(text("ANALYZE trade_observations"))
            db.commit()
        failed = False
        hs = "990042"[:6]
        for name, sql in QUERIES.items():
            params = {"hs": hs, **({"t": True} if ":t" in sql else {})}
            db.execute(text(sql), params).fetchall()  # warm
            t = time.time()
            rows = db.execute(text(sql), params).fetchall()
            ms = (time.time() - t) * 1000
            plan_sql = ("EXPLAIN " if pg else "EXPLAIN QUERY PLAN ") + sql
            plan = " ".join(str(r) for r in db.execute(text(plan_sql), params).fetchall())
            uses_index = ("Index" in plan) if pg else ("USING INDEX" in plan or "USING COVERING INDEX" in plan)
            ok = ms <= args.budget_ms and uses_index
            failed |= not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name:26} {ms:7.1f} ms  rows={len(rows):<5} index={'yes' if uses_index else 'NO'}")
        db.execute(text("DELETE FROM trade_observations WHERE source = 'SCALE_CHECK'"))
        db.execute(text("DELETE FROM hs_codes WHERE code LIKE '99%'"))
        db.commit()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
