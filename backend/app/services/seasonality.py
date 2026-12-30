"""Quarterly import seasonality from UN Comtrade monthly data. Only measured months are ever shown."""
from __future__ import annotations

import logging
import time
from datetime import date

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import Country, MonthlyImport
from app.services.cache_service import cache_service
from app.services.external_data import comtrade_code

logger = logging.getLogger("tradebridge.seasonality")
URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"  # keyless preview: one month per call, up to 500 rows


def quarterly_index(db: Session, hs_code: str, iso2_list: list[str]) -> list[dict]:
    """Average monthly imports per quarter against the year's average (100). Countries missing any month are left out."""
    rows = db.query(MonthlyImport).filter(MonthlyImport.hs_code == hs_code, MonthlyImport.reporter_iso2.in_(iso2_list)).all()
    by_year: dict[tuple[str, str], dict[int, float]] = {}
    for r in rows:
        by_year.setdefault((r.reporter_iso2, r.period[:4]), {})[int(r.period[4:])] = r.value_usd
    latest: dict[str, tuple[str, dict[int, float]]] = {}
    for (iso, year), months in by_year.items():
        if len(months) == 12 and sum(months.values()) > 0 and year > latest.get(iso, ("",))[0]:
            latest[iso] = (year, months)
    out = []
    for iso in iso2_list:
        if iso not in latest:
            continue
        year, months = latest[iso]
        mean = sum(months.values()) / 12
        for q in range(4):
            value = sum(months[m] for m in range(q * 3 + 1, q * 3 + 4)) / 3
            out.append({"iso2": iso, "quarter": f"Q{q + 1}", "index_pct": round(100 * value / mean), "year": year})
    return out


def fetch_year(db: Session, hs_code: str, iso2_list: list[str], year: int, pause: float = 1.0) -> int:
    """Download 12 months of imports for these countries and replace what was stored for that year."""
    codes = {str(comtrade_code(c)): c.iso2 for c in db.query(Country).filter(Country.iso2.in_(iso2_list)) if (c.m49_code or "").isdigit()}
    if not codes:
        return 0
    found: dict[tuple[str, str], float] = {}
    for month in range(1, 13):
        period = f"{year}{month:02d}"
        resp = httpx.get(URL, params={"reporterCode": ",".join(codes), "period": period, "cmdCode": hs_code, "flowCode": "M", "partnerCode": "0"}, timeout=20)
        resp.raise_for_status()
        for r in resp.json().get("data") or []:
            iso = codes.get(str(r.get("reporterCode")))
            if iso and str(r.get("cmdCode")) == hs_code and r.get("primaryValue") is not None:
                # Several rows can describe one total (by mode or procedure); the all-inclusive one is the largest.
                found[(iso, period)] = max(found.get((iso, period), 0.0), float(r["primaryValue"]))
        time.sleep(pause)
    db.execute(delete(MonthlyImport).where(MonthlyImport.hs_code == hs_code, MonthlyImport.reporter_iso2.in_(iso2_list), MonthlyImport.period.like(f"{year}%")))
    db.add_all([MonthlyImport(reporter_iso2=iso, hs_code=hs_code, period=p, value_usd=v) for (iso, p), v in found.items()])
    db.commit()
    return len(found)


def refresh_in_background(session_factory, hs_code: str, iso2_list: list[str]) -> None:
    """The newest full year is often incomplete, so load the last two finished years."""
    try:
        with session_factory() as db:
            for year in (date.today().year - 2, date.today().year - 1):
                fetch_year(db, hs_code, iso2_list, year)
    except Exception:
        logger.exception("Could not load monthly imports for HS %s", hs_code)
    finally:  # one year may have loaded before a failure; cached reports would hide it
        cache_service.invalidate_prefix("rep:")
