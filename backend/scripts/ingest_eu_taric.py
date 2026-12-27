"""Load EU preferential import duties (HS6, per exporter) from the official TARIC "Duties Import" Excel export.

    uv run python -m scripts.ingest_eu_taric --zip eu-taric-2026-12.zip
    uv run python -m scripts.ingest_eu_taric --download            # fetches the current month's mirror release

Source: DG TAXUD / CIRCABC TARIC raw data, republished unmodified as GitHub release assets by rousseauxy/taric-opendata
(EU reuse policy, Decision 2011/833/EU; (c) European Union). Rows are stored in `preferential_tariffs` with importer "EU"
and source "EU_TARIC"; the landed-cost lookup applies them to all 27 member states.

What is and is not modelled:
* Measure 142 "Tariff preference" for countries named individually, plus groups whose members the data itself states
  (Mercosur, Central America, EEA, Western Balkans, CARIFORUM, SADC EPA, ESA EPA).
* GSP general arrangements (2020), GSP+ (2027) and Everything But Arms (2005) for every member country the export itself lists
  ("Geographical areas composition"), minus the Commission's per-product exclusions ("Measure exclusions"; graduated goods).
  Compound or specific duties and quota-only preferences are skipped.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path
import xml.etree.ElementTree as ET

from sqlalchemy import delete, insert

from app.db.database import Base, SessionLocal, engine
from app.db.models import DataSource, HSCode, PreferentialTariff, TariffQuota

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SHEET = "Duties Import 01-99.xlsx"
REPO = "rousseauxy/taric-opendata"

GROUPS: dict[str, set[str]] = {
    "5500": {"AR", "BR", "PY", "UY"},  # Mercosur
    "2200": {"CR", "SV", "GT", "HN", "NI", "PA"},  # Central America
    "2012": {"IS", "LI", "NO"}, "2014": {"IS"},  # EEA
    "1098": {"AL", "BA", "ME", "MK", "XK", "RS"},  # Western Balkans (stated in the area description)
    "1033": {"AG", "BS", "BB", "BZ", "DM", "DO", "GD", "GY", "HT", "JM", "KN", "LC", "VC", "SR", "TT"},  # CARIFORUM
    "1035": {"BW", "LS", "MZ", "NA", "ZA", "SZ"},  # SADC EPA
    "1034": {"MG", "MU", "SC", "ZW", "KM"},  # Eastern and Southern Africa EPA
}
ALIASES = {"XS": "RS"}  # TARIC's code for Serbia

# GSP general arrangements (2020), GSP+ (2027) and Everything But Arms (2005). Members come from the export's own composition sheet.
# Graduation (the products a beneficiary lost) is published by the Commission as per-product exclusions in "Measure exclusions.xlsx";
# we honour those exactly instead of guessing sections.
GSP_GROUPS = {"2020": "GSP", "2027": "GSP+", "2005": "EBA"}
EXCLUSIONS_SHEET = "Measure exclusions.xlsx"
COMPOSITION_SHEET = "Geographical areas composition.xlsx"


def prefix_of(goods_code: str) -> str:
    """TARIC codes are hierarchical in 2-digit steps: 2700000000 means every code under heading 27."""
    code = goods_code.strip()
    while len(code) > 2 and code.endswith("00"):
        code = code[:-2]
    return code


def expand(goods_code: str, hs6_codes: list[str] | None) -> list[str]:
    """HS6 codes covered by a TARIC goods code (itself when it is already 6+ digits)."""
    pre = prefix_of(goods_code)
    if len(pre) >= 6:
        return [pre[:6]]
    return [c for c in (hs6_codes or []) if c.startswith(pre)]


def line_keys(goods_code: str, hs6_codes: list[str] | None) -> list[str]:
    """Distinct national-line keys: the 10-digit code itself, or every HS6 below a heading-level code."""
    return [goods_code] if len(prefix_of(goods_code)) >= 6 else expand(goods_code, hs6_codes)


def gsp_members(rows, today: date) -> dict[str, set[str]]:
    """{group id: member ISO2} for GSP, GSP+ and EBA, from the composition sheet (members active on `today`)."""
    out: dict[str, set[str]] = {}
    for r in rows:
        if r.get("A") in GSP_GROUPS and r.get("G") and active(r.get("I", ""), r.get("J", ""), today):
            out.setdefault(r["A"], set()).add(ALIASES.get(r["G"], r["G"]))
    return out


def gsp_exclusions(rows, today: date) -> dict[tuple[str, str], list[str]]:
    """{(group, exporter): [goods-code prefixes]} the Commission withholds from that beneficiary (measure 142)."""
    out: dict[tuple[str, str], list[str]] = {}
    for r in rows:
        if r.get("I") in GSP_GROUPS and r.get("J") == "142" and r.get("K") and active(r.get("D", ""), r.get("E", ""), today):
            out.setdefault((r["I"], ALIASES.get(r["K"], r["K"])), []).append(prefix_of(r["A"]))
    return out


def excluded(key: str, prefixes: list[str]) -> bool:
    """True when any exclusion overlaps the code. A partly excluded HS6 is dropped whole: this can understate a preference, never overstate it."""
    return any(key.startswith(x) or x.startswith(key) for x in prefixes)


def parse_pct(duty: str) -> float | None:
    m = re.fullmatch(r"\s*([\d.]+)\s*%\s*", duty or "")
    return float(m.group(1)) if m else None


def active(start: str, end: str, today: date) -> bool:
    d = lambda s: datetime.strptime(s, "%d-%m-%Y").date()
    return (not start or d(start) <= today) and (not end or d(end) >= today)


def iter_rows(xlsx: Path):
    with zipfile.ZipFile(xlsx) as z, z.open("xl/worksheets/sheet1.xml") as f:
        first = True
        for _, el in ET.iterparse(f):
            if el.tag != NS + "row":
                continue
            cells = {}
            for c in el:
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                t = c.find(f"{NS}is/{NS}t")
                cells[col] = (t.text or "") if t is not None else ""
            el.clear()
            if first:
                first = False
                continue
            yield cells


def build(rows, today: date, exclusions: dict[tuple[str, str], list[str]] | None = None,
          hs6_codes: list[str] | None = None, members: dict[str, set[str]] | None = None) -> tuple[dict[tuple[str, str], list[float]], dict[str, int]]:
    """{(exporter_iso2, hs6): [duty% per active national line]} and counts of what was left out."""
    pref: dict[tuple[str, str], float] = {}  # (exporter, national line) -> lowest active preferential rate
    exclusions = exclusions or {}
    members = members or {}
    skipped = {"compound_or_specific": 0, "group_not_modelled": 0}
    for r in rows:
        code, kind = r.get("L"), r.get("K", "")
        if code not in ("103", "142") or not active(r.get("D", ""), r.get("E", ""), today):
            continue
        hs10 = r["A"]
        pre = prefix_of(hs10)
        pct = parse_pct(r.get("J", ""))
        if pct is None:
            skipped["compound_or_specific"] += 1
            continue
        if code == "103":
            continue  # MFN comes from WITS; the EU rate is only needed to know a preference is lower, which the lookup checks
        if kind in GSP_GROUPS:
            for iso in members.get(kind, ()):
                ex = exclusions.get((kind, iso), [])
                for key in line_keys(hs10, hs6_codes):
                    if not excluded(key, ex):
                        pref[(iso, key)] = min(pct, pref.get((iso, key), pct))
            continue
        if kind in GROUPS:
            group = GROUPS[kind]
        elif len(kind) == 2 and kind.isalpha():
            group = {ALIASES.get(kind, kind)}
        else:
            skipped["group_not_modelled"] += 1
            continue
        for iso in group:
            for key in line_keys(hs10, hs6_codes):
                pref[(iso, key)] = min(pct, pref.get((iso, key), pct))
    by_lane: dict[tuple[str, str], list[float]] = {}
    for (iso, key), pct in pref.items():
        by_lane.setdefault((iso, key[:6]), []).append(pct)
    return by_lane, skipped


QUOTA_TYPES = {"122", "123", "143", "146", "147"}
ALL_ORIGINS = {"1008", "1011"}  # all third countries; erga omnes


def quotas(rows, today: date, members: dict[str, set[str]] | None = None) -> tuple[list[dict], int]:
    """Quotas in force today, one row per origin, HS6 and order number, and the number of lines whose origin group is not modelled."""
    found: dict[tuple[str, str, str], set[str]] = {}
    skipped = 0
    for r in rows:
        order, pre, kind = r.get("C", ""), prefix_of(r.get("A", "")), r.get("K", "")
        if r.get("L") not in QUOTA_TYPES or not order or len(pre) < 6 or not active(r.get("D", ""), r.get("E", ""), today):
            continue
        if kind in ALL_ORIGINS:
            origins = {"**"}
        elif len(kind) == 2 and kind.isalpha():
            origins = {ALIASES.get(kind, kind)}
        else:
            origins = GROUPS.get(kind) or (members or {}).get(kind) or set()
        if not origins:
            skipped += 1
        duty = re.sub(r"(\d+)\.(\d*?)0+(?=\D|$)", lambda m: m[1] + (f".{m[2]}" if m[2] else ""), " ".join(r.get("J", "").split())).replace(" %", "%")
        for iso in origins:
            found.setdefault((iso, pre[:6], order), set()).add(duty)
    return [{"importer_area": "EU", "origin_iso2": o, "hs_code": h, "order_number": n, "in_quota_duty": next(iter(d))[:120] if len(d) == 1 else "rate varies by code",
             "source_id": "EU_TARIC_QUOTAS"} for (o, h, n), d in found.items()], skipped


def load_quotas(db, rows: list[dict]) -> int:
    db.execute(delete(TariffQuota).where(TariffQuota.importer_area == "EU"))
    for i in range(0, len(rows), 20_000):
        db.execute(insert(TariffQuota), rows[i:i + 20_000])
    db.commit()
    return len(rows)


def load(db, by_lane: dict[tuple[str, str], list[float]]) -> int:
    db.execute(delete(PreferentialTariff).where(PreferentialTariff.importer_iso2 == "EU"))
    now, year = date.today().isoformat(), date.today().year
    rows = [{"importer_iso2": "EU", "exporter_iso2": iso, "hs_code": hs6, "year": year, "tariff_type": "PREF",
             "avg_pct": round(sum(v) / len(v), 2), "min_pct": min(v), "max_pct": max(v), "source_id": "EU_TARIC", "retrieved_at": now}
            for (iso, hs6), v in by_lane.items()]
    for i in range(0, len(rows), 20_000):
        db.execute(insert(PreferentialTariff), rows[i:i + 20_000])
    if not db.query(DataSource).filter(DataSource.id == "EU_TARIC").first():
        db.add(DataSource(id="EU_TARIC", name="EU TARIC preferential duties (DG TAXUD)", source_type="tariffs",
                          license="EU reuse policy (Decision 2011/833/EU)", retrieved_at=now, status="official"))
    db.query(DataSource).filter(DataSource.id == "EU_TARIC").update({"retrieved_at": now})
    db.commit()
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--download", action="store_true")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="taric_"))
    zpath = a.zip
    if a.download:
        tag = f"eu-{date.today():%Y-%m}"
        subprocess.run(["gh", "release", "download", tag, "-R", REPO, "-p", "eu-taric-*.zip", "-D", str(tmp)], check=True)
        zpath = next(tmp.glob("eu-taric-*.zip"))
    if not zpath:
        ap.error("give --zip or --download")
    with zipfile.ZipFile(zpath) as z:
        z.extract(SHEET, tmp)
        z.extract(EXCLUSIONS_SHEET, tmp)
        z.extract(COMPOSITION_SHEET, tmp)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        hs6_codes = [c for (c,) in db.query(HSCode.code) if len(c) == 6]
        excl = gsp_exclusions(iter_rows(tmp / EXCLUSIONS_SHEET), date.today())
        mem = gsp_members(iter_rows(tmp / COMPOSITION_SHEET), date.today())
        by_lane, skipped = build(iter_rows(tmp / SHEET), date.today(), excl, hs6_codes, mem)
        n = load(db, by_lane)
        quota_rows, quota_skipped = quotas(iter_rows(tmp / SHEET), date.today(), mem)
        q = load_quotas(db, quota_rows)
    print(f"{n:,} EU preferential lanes loaded for {len({k[0] for k in by_lane})} exporters; left out: {skipped}")
    print(f"{q:,} EU tariff-quota entries loaded; {quota_skipped:,} lines for country groups left out")


if __name__ == "__main__":
    main()
