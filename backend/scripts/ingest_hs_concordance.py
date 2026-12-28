"""Load the official UN Statistics Division HS2022 -> HS2017 correspondence table (keyless download).

    uv run python -m scripts.ingest_hs_concordance --xlsx <path>     # or omit --xlsx to download it

Standard library only: the XLSX is read as zipped XML, so nothing from the file is ever executed.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.db.models import HsConcordance

URL = "https://unstats.un.org/unsd/classifications/Econ/tables/HS2022toHS2017ConversionAndCorrelationTables.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_rows(xlsx: Path) -> list[list[str]]:
    with zipfile.ZipFile(xlsx) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")) for si in root.findall("m:si", NS)]
        sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
        rows: list[list[str]] = []
        for r in ET.fromstring(z.read(sheet)).iter(f"{{{NS['m']}}}row"):
            cells: dict[int, str] = {}
            for c in r.findall("m:c", NS):
                col = 0
                for ch in re.match(r"[A-Z]+", c.get("r", "A")).group(0):
                    col = col * 26 + ord(ch) - 64
                v = c.find("m:v", NS)
                if v is None or v.text is None:
                    continue
                cells[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
            if cells:
                rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)])
        return rows


def parse_pairs(rows: list[list[str]]) -> list[tuple[str, str]]:
    """Pairs of (HS2022 code, HS2017 code) from the first two 6-digit columns of each data row."""
    pairs = []
    for row in rows:
        codes = [re.sub(r"\D", "", c) for c in row[:6]]
        codes = [c for c in codes if len(c) == 6]
        if len(codes) >= 2:
            pairs.append((codes[0], codes[1]))
    return sorted(set(pairs))


def load(db: Session, pairs: list[tuple[str, str]]) -> int:
    db.query(HsConcordance).delete()
    db.add_all(HsConcordance(hs2022=a, hs2017=b) for a, b in pairs)
    db.commit()
    return len(pairs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", type=Path)
    args = ap.parse_args()
    path = args.xlsx
    if not path:
        path = Path(tempfile.mkdtemp(prefix="hsmap_")) / "hs.xlsx"
        urllib.request.urlretrieve(URL, path)
    pairs = parse_pairs(read_rows(path))
    if len(pairs) < 3000:
        sys.exit(f"Only {len(pairs)} pairs parsed; the file layout may have changed. Nothing was written.")
    with SessionLocal() as db:
        print(f"Loaded {load(db, pairs)} HS2022<->HS2017 pairs")


if __name__ == "__main__":
    main()
