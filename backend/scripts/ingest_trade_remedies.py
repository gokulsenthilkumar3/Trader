"""Load the EU's anti-dumping, countervailing and Russia/Belarus additional duties from the TARIC open-data export.

    uv run python -m scripts.ingest_trade_remedies --zip eu-taric-YYYY-MM.zip     # the file ingest_eu_taric uses
    uv run python -m scripts.ingest_trade_remedies --download

Source: the "Taric measures" workbook (measure types 551/552 anti-dumping, 553/554 countervailing, 695 additional duties).
Only measures in force today are kept. A product is matched at HS6; one HS6 can hold several 10-digit CN codes and the
measure may cover only some of them, so the quote says to check the exact code. Company-specific rates are summarised as a range.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from app.db.database import Base, SessionLocal, engine
from app.db.models import DataSource, TradeRemedy

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SHEET_PREFIX = "Taric measures"
REPO = "rousseauxy/taric-opendata"
KINDS = {"551": "ANTIDUMPING", "552": "ANTIDUMPING", "553": "COUNTERVAIL", "554": "COUNTERVAIL", "695": "ADDITIONAL"}
ADDITIONAL_ORIGINS = {"RU", "BY"}  # type 695 also appears for "all origins" (quota rebalancing); only the Russia/Belarus measures are kept
ALIASES = {"XS": "RS"}
PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def excel_date(serial: str | None) -> date | None:
    return date(1899, 12, 30) + timedelta(days=int(float(serial))) if serial else None


def iter_measures(xlsx: Path):
    """Rows of every sheet as {column letter: text}; this workbook stores its text in a shared-string table."""
    with zipfile.ZipFile(xlsx) as z:
        strings: list[str] = []
        for _, el in ET.iterparse(z.open("xl/sharedStrings.xml")):
            if el.tag == NS + "si":
                strings.append("".join(t.text or "" for t in el.iter(NS + "t")))
                el.clear()
        for sheet in sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet")):
            with z.open(sheet) as f:
                for _, el in ET.iterparse(f):
                    if el.tag != NS + "row":
                        continue
                    row = {}
                    for c in el:
                        v = c.find(NS + "v")
                        row[re.match(r"[A-Z]+", c.get("r")).group(0)] = "" if v is None else (strings[int(v.text)] if c.get("t") == "s" else v.text)
                    el.clear()
                    yield row


def build(rows, today: date, hs6_codes: set[str]) -> list[dict]:
    """Aggregate in-force measures by (origin, HS6, kind)."""
    agg: dict[tuple, dict] = {}
    for r in rows:
        kind = KINDS.get(r.get("L", "").strip())
        origin = ALIASES.get(r.get("K", ""), r.get("K", ""))
        goods = r.get("A", "")
        if not kind or len(origin) != 2 or len(goods) < 6 or goods[:6] not in hs6_codes:
            continue
        if kind == "ADDITIONAL" and origin not in ADDITIONAL_ORIGINS:
            continue
        start, end = excel_date(r.get("D")), excel_date(r.get("E"))
        if (start and start > today) or (end and end < today):
            continue
        duty = r.get("J", "")
        pcts = [float(x) for x in PCT.findall(duty)]
        a = agg.setdefault((origin, goods[:6], kind), {"codes": set(), "pcts": [], "specific": False, "legal": r.get("I", "")})
        a["codes"].add(goods)
        a["pcts"] += pcts
        a["specific"] = a["specific"] or ("%" not in duty or bool(re.search(r"[A-Z]{3}\s+[A-Z]{3}", duty)))
    return [{"importer_area": "EU", "origin_iso2": o, "hs_code": h, "kind": k, "min_pct": min(a["pcts"]) if a["pcts"] else None,
             "max_pct": max(a["pcts"]) if a["pcts"] else None, "has_specific_duty": a["specific"], "cn_codes": len(a["codes"]), "legal_base": a["legal"]}
            for (o, h, k), a in agg.items()]


def build_uk(lines, today: date, hs6_codes: set[str]) -> list[dict]:
    """UK remedies from a scan of the official UK Trade Tariff API (one JSON object per measure: code, type, area, duty, start, end)."""
    agg: dict[tuple, dict] = {}
    for m in lines:
        kind = KINDS.get(str(m.get("type")))
        origin = m.get("area") or ""
        code = m.get("code") or ""
        if not kind or kind == "ADDITIONAL" or len(origin) != 2 or code[:6] not in hs6_codes:
            continue
        start = date.fromisoformat(m["start"][:10]) if m.get("start") else None
        end = date.fromisoformat(m["end"][:10]) if m.get("end") else None
        if (start and start > today) or (end and end < today):
            continue
        duty = m.get("duty") or ""
        a = agg.setdefault((origin, code[:6], kind), {"codes": set(), "pcts": [], "specific": False})
        a["codes"].add(code)
        a["pcts"] += [float(x) for x in PCT.findall(duty)]
        a["specific"] = a["specific"] or "%" not in duty
    return [{"importer_area": "GB", "origin_iso2": o, "hs_code": h, "kind": k, "min_pct": min(a["pcts"]) if a["pcts"] else None,
             "max_pct": max(a["pcts"]) if a["pcts"] else None, "has_specific_duty": a["specific"], "cn_codes": len(a["codes"]),
             "legal_base": "UK Trade Tariff", "source_id": "UK_TRADE_TARIFF_REMEDIES"} for (o, h, k), a in agg.items()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--uk-scan", type=Path, help="JSON-lines scan of the UK Trade Tariff (loads UK remedies instead of the EU ones)")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.uk_scan:
        import json

        from app.db.models import HSCode

        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            hs6 = {c for (c,) in db.query(HSCode.code) if len(c) == 6}
            rows = build_uk((json.loads(x) for x in a.uk_scan.read_text(encoding="utf-8").splitlines() if x.strip()), date.today(), hs6)
            print(f"{len(rows):,} UK origin x HS6 remedies in force")
            if a.dry_run:
                return
            db.query(TradeRemedy).filter(TradeRemedy.importer_area == "GB").delete()
            db.bulk_insert_mappings(TradeRemedy, rows)
            today = date.today().isoformat()
            if not db.query(DataSource).filter(DataSource.id == "UK_TRADE_TARIFF_REMEDIES").first():
                db.add(DataSource(id="UK_TRADE_TARIFF_REMEDIES", name="UK Trade Tariff anti-dumping and countervailing duties", source_type="tariff",
                                  license="Open Government Licence v3.0", retrieved_at=today, status="official"))
            db.query(DataSource).filter(DataSource.id == "UK_TRADE_TARIFF_REMEDIES").update({"retrieved_at": today})
            db.commit()
            print("written")
        return
    tmp = Path(tempfile.mkdtemp(prefix="taric_rem_"))
    zpath = a.zip
    if a.download:
        subprocess.run(["gh", "release", "download", f"eu-{date.today():%Y-%m}", "-R", REPO, "-p", "eu-taric-*.zip", "-D", str(tmp)], check=True)
        zpath = next(tmp.glob("eu-taric-*.zip"))
    if not zpath:
        ap.error("give --zip or --download")
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.startswith(SHEET_PREFIX))
        z.extract(name, tmp)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        from app.db.models import HSCode

        hs6 = {c for (c,) in db.query(HSCode.code) if len(c) == 6}
        rows = build(iter_measures(tmp / name), date.today(), hs6)
        by_kind: dict[str, int] = defaultdict(int)
        for r in rows:
            by_kind[r["kind"]] += 1
        print(f"{len(rows):,} origin x HS6 remedies in force: {dict(by_kind)}")
        if a.dry_run:
            return
        db.query(TradeRemedy).filter(TradeRemedy.importer_area == "EU").delete()
        db.bulk_insert_mappings(TradeRemedy, rows)
        today = date.today().isoformat()
        if not db.query(DataSource).filter(DataSource.id == "EU_TARIC_TRADE_REMEDIES").first():
            db.add(DataSource(id="EU_TARIC_TRADE_REMEDIES", name="EU TARIC anti-dumping, countervailing and additional duties", source_type="tariff",
                              license="EU open data (reuse authorised)", retrieved_at=today, status="official"))
        db.query(DataSource).filter(DataSource.id == "EU_TARIC_TRADE_REMEDIES").update({"retrieved_at": today})
        db.commit()
        print("written")


if __name__ == "__main__":
    main()
