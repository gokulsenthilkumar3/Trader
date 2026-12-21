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


@dataclass
class TariffObs:
    hs_code: str
    partner: str
    year: int
    tariff_type: str  # MFN | PRF | ...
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
    """Stream-parse SDMX generic XML; yields the latest observation per (product, partner)."""
    best: dict[tuple[str, str], TariffObs] = {}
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
            cur = best.get((product, partner))
            if cur is None or o.year > cur.year:
                best[(product, partner)] = o
        el.clear()
    yield from best.values()


def fetch(reporter: str, partner: str = "000", product: str = "", measure: str = "reported",
          start: int = 2019, end: int = 2025, timeout: float = 180.0) -> list[TariffObs]:
    """One WITS call. Returns [] when the reporter has no data. Raises on transport errors."""
    url = f"{BASE}A.{reporter}.{partner}.{product}.{measure}/?startperiod={start}&endperiod={end}&format=JSON"
    for attempt in range(3):
        try:
            r = httpx.get(url, timeout=timeout)
        except httpx.HTTPError:
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 200:
            return list(parse_series(r.content))
        if r.status_code in (400, 404):
            return []  # no such series for this reporter/partner/product
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"WITS request failed: {url}")
