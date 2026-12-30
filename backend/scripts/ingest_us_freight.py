"""Load real shipping charges from the US Census Bureau merchandise import files (no key needed).

    uv run python -m scripts.ingest_us_freight --download 2025        # fetches IMDB<YY>12.ZIP (about 290 MB)
    uv run python -m scripts.ingest_us_freight --zip IMDB2512.ZIP

The December file carries full-year totals per HTS commodity, origin country and mode: customs value, shipping
weight and *import charges* (freight, insurance and related charges from the foreign port to the US port). Totals are
rolled up to HS6 and stored per origin and mode (SEA = vessel, AIR). Public domain (US Government work).
Only lanes INTO the United States are observed; other destinations keep the benchmark.
"""
from __future__ import annotations

import argparse
import re
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from sqlalchemy import delete, insert

from app.db.database import Base, SessionLocal, engine
from app.db.models import Country, DataSource, ObservedFreight

URL = "https://www.census.gov/trade/downloads/{year}/Merch/im_m/IMDB{yy}12.ZIP"
MIN_KG = 20_000  # ignore thin cells: charges per kg are noisy on small shipments
# 0-based (start, end) slices of the 15-character *_yr fields in IMP_DETL.txt
F = {"air_val": (553, 568), "air_wgt": (568, 583), "air_cha": (583, 598),
     "ves_val": (598, 613), "ves_wgt": (613, 628), "ves_cha": (628, 643)}
# Census country names that differ from our country table
NAME_FIXES = {"KOREA, SOUTH": "SOUTH KOREA", "KOREA, NORTH": "NORTH KOREA", "RUSSIA": "RUSSIAN FEDERATION", "VIETNAM": "VIET NAM",
              "TAIWAN": "TAIWAN", "TURKEY": "TURKIYE", "BURMA": "MYANMAR", "CZECH REPUBLIC": "CZECHIA", "HONG KONG": "HONG KONG",
              "MACAU": "MACAO", "LAOS": "LAO PDR", "SYRIA": "SYRIAN ARAB REPUBLIC", "IRAN": "IRAN, ISLAMIC REP.", "EGYPT": "EGYPT, ARAB REP.",
              "VENEZUELA": "VENEZUELA, RB", "YEMEN": "YEMEN, REP.", "BAHAMAS, THE": "BAHAMAS", "GAMBIA, THE": "GAMBIA", "BRUNEI": "BRUNEI DARUSSALAM",
              "CONGO (BRAZZAVILLE)": "CONGO, REP.", "CONGO (KINSHASA)": "CONGO, DEM. REP.", "COTE D'IVOIRE": "COTE D'IVOIRE", "KYRGYZSTAN": "KYRGYZ REPUBLIC",
              "SLOVAKIA": "SLOVAK REPUBLIC", "EAST TIMOR": "TIMOR-LESTE", "MACEDONIA": "NORTH MACEDONIA", "SWAZILAND": "ESWATINI"}


def norm(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", name.upper()).strip()


def census_country_map(zf: zipfile.ZipFile, countries: dict[str, str]) -> dict[str, str]:
    """Census 4-digit country code -> ISO2, matched on name against our country table."""
    by_name = {norm(n): iso for iso, n in countries.items()}
    out: dict[str, str] = {}
    for line in zf.read("COUNTRY.txt").decode("latin-1").splitlines():
        code, name = line[:4], line[11:61].strip()
        key = norm(NAME_FIXES.get(name.upper(), name))
        if key in by_name:
            out[code] = by_name[key]
    return out


def to_int(s: str) -> int:
    s = s.strip()
    return int(s) if s else 0


def aggregate(lines, cmap: dict[str, str]) -> dict[tuple[str, str], dict[str, int]]:
    acc: dict[tuple[str, str], dict[str, int]] = {}
    for ln in lines:
        iso = cmap.get(ln[10:14])
        if not iso or len(ln) < 643:
            continue
        v = {k: to_int(ln[a:b]) for k, (a, b) in F.items()}
        if not any(v.values()):
            continue
        cell = acc.setdefault((iso, ln[:6]), dict.fromkeys(F, 0))
        for k, n in v.items():
            cell[k] += n
    return acc


def rows_from(acc, year: int):
    for (iso, hs6), c in acc.items():
        for mode, p in (("SEA", "ves"), ("AIR", "air")):
            kg, cha, val = c[f"{p}_wgt"], c[f"{p}_cha"], c[f"{p}_val"]
            if kg >= MIN_KG and cha > 0 and val > 0:
                yield {"origin_iso2": iso, "hs_code": hs6, "mode": mode, "usd_per_kg": round(cha / kg, 4),
                       "charges_pct_of_value": round(100 * cha / val, 2), "weight_kg": float(kg), "value_usd": float(val), "year": year}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--download", type=int, metavar="YEAR")
    a = ap.parse_args()
    path = a.zip
    if a.download:
        path = Path(tempfile.mkdtemp(prefix="census_")) / "imdb.zip"
        print("downloading ...", flush=True)
        urllib.request.urlretrieve(URL.format(year=a.download, yy=str(a.download)[2:]), path)
    if not path:
        ap.error("give --zip or --download YEAR")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        countries = {c.iso2: c.name for c in db.query(Country)}
        with zipfile.ZipFile(path) as zf:
            cmap = census_country_map(zf, countries)
            year = int(re.search(r"IMDB(\d\d)12", path.name.upper() if "IMDB" in path.name.upper() else "IMDB2512").group(1)) + 2000
            with zf.open("IMP_DETL.txt") as f:
                acc = aggregate((raw.decode("latin-1") for raw in f), cmap)
        rows = list(rows_from(acc, year))
        db.execute(delete(ObservedFreight))
        for i in range(0, len(rows), 20_000):
            db.execute(insert(ObservedFreight), rows[i:i + 20_000])
        if not db.query(DataSource).filter(DataSource.id == "US_CENSUS_IMPORT_CHARGES").first():
            db.add(DataSource(id="US_CENSUS_IMPORT_CHARGES", name="US Census Bureau merchandise imports: import charges by mode", source_type="freight",
                              license="US Government work (public domain)", retrieved_at=str(year), status="official"))
        db.query(DataSource).filter(DataSource.id == "US_CENSUS_IMPORT_CHARGES").update({"retrieved_at": str(year)})
        db.commit()
    print(f"{len(rows):,} observed freight cells for {len({r['origin_iso2'] for r in rows})} origin countries ({len(cmap)} Census codes matched)")


if __name__ == "__main__":
    main()
