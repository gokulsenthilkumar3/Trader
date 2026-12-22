"""Download and load the public OFAC SDN (entities + aliases), UN Security Council, UK (FCDO) and EU consolidated sanctions lists. Keyless.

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
UK_LIST = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml"
# The EU Financial Sanctions Files public download token (published by the Commission for open use).
EU_LIST = "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw"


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


def _safe_xml(xml_bytes: bytes, label: str) -> ET.Element:
    if b"<!DOCTYPE" in xml_bytes[:4096].upper() or b"<!ENTITY" in xml_bytes[:200000].upper():
        raise SystemExit(f"{label} declares a DOCTYPE/ENTITY; refusing to parse.")
    return ET.fromstring(xml_bytes)


def uk_entries(xml_bytes: bytes) -> list[dict]:
    """UK Sanctions List (FCDO): designations of type Entity, primary name plus aliases."""
    out = []
    for d in _safe_xml(xml_bytes, "UK list").iter("Designation"):
        if (d.findtext("IndividualEntityShip") or "").strip() != "Entity":
            continue
        uid, regime = (d.findtext("UniqueID") or "").strip(), (d.findtext("RegimeName") or "").strip()
        for n in d.iter("Name"):
            name = (n.findtext("Name6") or "").strip()
            if name:
                out.append({"source": "UK_SANCTIONS", "uid": uid, "name": name, "alias": (n.findtext("NameType") or "").strip() != "Primary Name",
                            "country": "", "programs": regime})
    return out


def eu_entries(xml_bytes: bytes) -> list[dict]:
    """EU consolidated financial sanctions list: enterprises with every name variant."""
    ns = "{http://eu.europa.ec/fpi/fsd/export}"
    out = []
    for ent in _safe_xml(xml_bytes, "EU list").iter(ns + "sanctionEntity"):
        subject = ent.find(ns + "subjectType")
        if subject is None or subject.get("classificationCode") != "E":
            continue
        uid = ent.get("euReferenceNumber") or ent.get("logicalId") or ""
        reg = ent.find(ns + "regulation")
        programme = reg.get("programme", "") if reg is not None else ""
        seen: set[str] = set()
        for i, a in enumerate(ent.findall(ns + "nameAlias")):
            name = (a.get("wholeName") or "").strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append({"source": "EU_FSF", "uid": uid, "name": name, "alias": i > 0, "country": "", "programs": programme})
    return out


def main() -> None:
    entries = ofac_entries(fetch(OFAC_SDN), fetch(OFAC_ALT)) + un_entries(fetch(UN_LIST)) + uk_entries(fetch(UK_LIST)) + eu_entries(fetch(EU_LIST))
    if len(entries) < 4000:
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
