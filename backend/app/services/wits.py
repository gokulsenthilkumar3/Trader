"""World Bank WITS / UNCTAD TRAINS tariff access (free, no API key).

Endpoint: https://wits.worldbank.org/API/V1/SDMX/V21/rest/data/DF_WITS_Tariff_TRAINS/
Key:      A.<reporterM49>.<partnerM49|000>.<hs6 | empty for all>.<reported|aveestimated>  (trailing slash required)
Reporter 918 is the European Union (single common external tariff for all member states).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import io
import time
import xml.etree.ElementTree as ET

import httpx

BASE = "https://wits.worldbank.org/API/V1/SDMX/V21/rest/data/DF_WITS_Tariff_TRAINS/"
G = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/generic}"

EU27 = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}
EU_REPORTER = "918"
WITS_CODE_OVERRIDES = {"US": "840", "CH": "756", "NO": "578", "PA": "591", "RS": "891", "ET": "231", "KN": "659"}  # the DB holds Comtrade-style codes (842, 757, 579) that WITS rejects


def wits_code(iso2: str, m49: str) -> str:
    return WITS_CODE_OVERRIDES.get(iso2, str(int(m49)).zfill(3))  # WITS needs zero-padded 3-digit codes (036, not 36)


@dataclass
class TariffObs:
    hs_code: str
    partner: str
    year: int
    tariff_type: str  # MFN | PREF
    avg: float
    min: float | None
    max: float | None
    lines: int


def _fl(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def parse_series(content: bytes) -> Iterator[TariffObs]:
    """Stream-parse SDMX generic XML; yields the latest observation per (product, partner, tariff type).

    TARIFFTYPE is MFN or PREF (preferential). Preferential data lags MFN by a couple of years, so both are kept.
    """
    best: dict[tuple[str, str, str], TariffObs] = {}
    for _, el in ET.iterparse(io.BytesIO(content), events=("end",)):
        if el.tag != f"{G}Series":
            continue
        key = {v.get("id"): v.get("value") for v in el.find(f"{G}SeriesKey")}
        product, partner = key.get("PRODUCTCODE", ""), key.get("PARTNER", "")
        for obs in el.findall(f"{G}Obs"):
            year = int(obs.find(f"{G}ObsDimension").get("value"))
            val = _fl(obs.find(f"{G}ObsValue").get("value"))
            if val is None:
                continue
            attrs = {v.get("id"): v.get("value") for v in obs.find(f"{G}Attributes")}
            o = TariffObs(
                hs_code=product, partner=partner, year=year, tariff_type=attrs.get("TARIFFTYPE", "MFN"),
                avg=val, min=_fl(attrs.get("MIN_RATE")), max=_fl(attrs.get("MAX_RATE")),
                lines=int(float(attrs.get("TOTALNOOFLINES") or 0)),
            )
            tt = "PREF" if o.tariff_type in ("PRF", "PREF") else o.tariff_type
            o.tariff_type = tt
            cur = best.get((product, partner, tt))
            if cur is None or o.year > cur.year:
                best[(product, partner, tt)] = o
        el.clear()
    yield from best.values()


def fetch(reporter: str, partner: str = "000", product: str = "", measure: str = "reported",
          start: int = 2022, end: int = 2022, timeout: float = 180.0, attempts: int = 3) -> list[TariffObs]:
    """One WITS call. Returns [] when there is no such series. Raises on transport errors.

    All-products calls must span a single year (multi-year wildcard responses are rejected with 413).
    """
    url = f"{BASE}A.{reporter}.{partner}.{product}.{measure}/?startperiod={start}&endperiod={end}&format=JSON"
    for attempt in range(attempts):
        try:
            r = httpx.get(url, timeout=timeout)
        except httpx.HTTPError:
            if attempt + 1 < attempts:
                time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 200:
            return list(parse_series(r.content))
        if r.status_code in (400, 404):
            return []  # no such series for this reporter/partner/product
        if attempt + 1 < attempts:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"WITS request failed: {url}")


def fetch_latest(reporter: str, partner: str = "000", product: str = "", measure: str = "reported",
                 years: tuple[int, ...] = (2024, 2023, 2022, 2021, 2020, 2019, 2018, 2017, 2016, 2015, 2014, 2013, 2012)) -> list[TariffObs]:
    """Newest year that has data (WITS lags 1-3 years and differs by country)."""
    for y in years:
        got = fetch(reporter, partner, product, measure, start=y, end=y)
        if got:
            return got
    return []
