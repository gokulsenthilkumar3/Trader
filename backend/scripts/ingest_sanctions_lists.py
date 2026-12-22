"""Download and load the public OFAC SDN (entities + aliases) and UN Security Council consolidated lists. Keyless.

    uv run python -m scripts.ingest_sanctions_lists

Entities only (companies); individuals, vessels and aircraft are skipped because we screen company names.
Refuses to load a file that declares a DOCTYPE/ENTITY (XML entity-expansion safety) or looks truncated.
"""
from __future__ import annotations

import csv
import io
import sys
import urllib.request
import xml.etree.ElementTree as ET

from app.db.database import SessionLocal
from app.db.models import SanctionsEntry
from app.services.sanctions_screening import normalize, reset_cache

OFAC_SDN = "https://www.treasury.gov/ofac/downloads/sdn.csv"
OFAC_ALT = "https://www.treasury.gov/ofac/downloads/alt.csv"
UN_LIST = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def ofac_entries(sdn: bytes, alt: bytes) -> list[dict]:
    out, entity_ids = [], {}
    for row in csv.reader(io.StringIO(sdn.decode("latin-1"))):
        if len(row) < 4 or row[2].strip() not in ("-0-", ""):  # blank type = entity (person/vessel/aircraft carry a type)
            continue
        uid = row[0].strip()
        entity_ids[uid] = (row[3].strip().strip("-0-").strip(), row[1].strip())
        out.append({"source": "OFAC_SDN", "uid": uid, "name": row[1].strip(), "alias": False, "country": "", "programs": row[3].strip()})
    for row in csv.reader(io.StringIO(alt.decode("latin-1"))):
        if len(row) >= 4 and row[0].strip() in entity_ids and row[3].strip() not in ("", "-0-"):
            out.append({"source": "OFAC_SDN", "uid": row[0].strip(), "name": row[3].strip(), "alias": True, "country": "",
                        "programs": entity_ids[row[0].strip()][0]})
    return out


def un_entries(xml_bytes: bytes) -> list[dict]:
    head = xml_bytes[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in xml_bytes[:200000].upper():
        raise SystemExit("UN list declares a DOCTYPE/ENTITY; refusing to parse.")
    root = ET.fromstring(xml_bytes)
    out = []
    for ent in root.iter("ENTITY"):
        uid = (ent.findtext("DATAID") or "").strip()
        names = [ent.findtext("FIRST_NAME") or ""] + [a.findtext("ALIAS_NAME") or "" for a in ent.findall("ENTITY_ALIAS")]
        for i, n in enumerate(n.strip() for n in names):
            if n:
                out.append({"source": "UN_SC", "uid": uid, "name": n, "alias": i > 0, "country": "", "programs": (ent.findtext("UN_LIST_TYPE") or "").strip()})
    return out


def main() -> None:
    entries = ofac_entries(fetch(OFAC_SDN), fetch(OFAC_ALT)) + un_entries(fetch(UN_LIST))
    if len(entries) < 2000:
        sys.exit(f"Only {len(entries)} entries parsed; the list formats may have changed. Nothing was written.")
    with SessionLocal() as db:
        db.query(SanctionsEntry).delete()
        db.add_all(
            SanctionsEntry(source=e["source"], source_uid=e["uid"], name=e["name"][:400], name_norm=normalize(e["name"])[:400],
                           is_alias=e["alias"], country=e["country"], programs=e["programs"][:200])
            for e in entries if normalize(e["name"])
        )
        from datetime import date

        from app.db.models import DataSource

        src = db.get(DataSource, "SANCTIONS_LISTS") or DataSource(id="SANCTIONS_LISTS", name="OFAC SDN and UN Security Council consolidated lists",
                                                                  source_type="sanctions", license="US Government work / UN public list", status="official")
        src.retrieved_at = date.today().isoformat()
        db.merge(src)
        db.commit()
    reset_cache()
    print(f"Loaded {len(entries)} sanctioned entity names")


if __name__ == "__main__":
    main()
