"""Look a company up in free official registers: GLEIF (legal entity identifiers) and EU VIES (VAT numbers)."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

import httpx

EU_VAT_PREFIXES = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU", "IE", "IT", "LT", "LU", "LV",
                   "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK", "XI"}
_LEGAL_FORMS = {"ltd", "limited", "llc", "inc", "incorporated", "corp", "corporation", "co", "company", "plc", "pvt", "private", "gmbh", "ag",
                "sa", "sas", "srl", "spa", "bv", "nv", "oy", "ab", "as", "the"}


class RegistryUnavailable(Exception):
    """The register could not be reached; this says nothing about the company."""


def name_similarity(a: str, b: str) -> float:
    def key(s: str) -> str:
        return " ".join(w for w in re.sub(r"[^\w\s]", " ", s.lower()).split() if w not in _LEGAL_FORMS)

    return round(SequenceMatcher(None, key(a), key(b)).ratio(), 2)


def valid_lei(lei: str) -> bool:
    """ISO 17442 format and ISO 7064 mod 97-10 check digits."""
    return bool(re.fullmatch(r"[A-Z0-9]{18}\d{2}", lei)) and int("".join(str(int(c, 36)) for c in lei)) % 97 == 1


def _get(url: str) -> httpx.Response:
    try:
        resp = httpx.get(url, timeout=10, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise RegistryUnavailable(str(exc)) from exc
    if resp.status_code >= 500 or resp.status_code == 429:
        raise RegistryUnavailable(f"HTTP {resp.status_code}")
    return resp


def check_lei(lei: str, company_name: str, country_iso2: str) -> dict:
    resp = _get(f"https://api.gleif.org/api/v1/lei-records/{lei}")
    base = {"register": "GLEIF", "number": lei, "checked_at": datetime.now(timezone.utc).isoformat()}
    if resp.status_code != 200:
        return {**base, "found": False, "matches": False, "note": "No company has this LEI."}
    attrs = resp.json()["data"]["attributes"]
    entity = attrs["entity"]
    name, country = entity["legalName"]["name"], (entity.get("legalAddress") or {}).get("country", "")
    active, score = entity.get("status") == "ACTIVE", name_similarity(name, company_name)
    problems = []
    if not active:
        problems.append("the register lists it as inactive")
    if country != country_iso2:
        problems.append(f"it is registered in {country}, not {country_iso2}")
    if score < 0.8:
        problems.append("the registered name is different")
    return {**base, "found": True, "registered_name": name, "country": country, "active": active, "name_match": score,
            "lei_status": attrs.get("registration", {}).get("status", ""), "matches": not problems,
            "note": "; ".join(problems) or "Name, country and status agree."}


def check_vat(vat: str, company_name: str, country_iso2: str) -> dict:
    prefix, number = vat[:2], vat[2:]
    data = _get(f"https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{prefix}/vat/{number}").json()
    if data.get("userError") not in ("VALID", "INVALID"):  # member-state service down, rate limit, ...
        raise RegistryUnavailable(str(data.get("userError")))
    base = {"register": "VIES", "number": vat, "checked_at": datetime.now(timezone.utc).isoformat()}
    if not data.get("isValid"):
        return {**base, "found": False, "matches": False, "note": "VIES says this VAT number is not valid for cross-border trade."}
    name = (data.get("name") or "").strip("- ")
    score = name_similarity(name, company_name) if name else None
    problems = []
    if {"EL": "GR", "XI": "GB"}.get(prefix, prefix) != country_iso2:
        problems.append(f"the VAT number is from {prefix}, not {country_iso2}")
    if score is None:
        problems.append("the member state does not publish the company name, so it could not be compared")
    elif score < 0.8:
        problems.append("the registered name is different")
    return {**base, "found": True, "registered_name": name, "country": prefix, "active": True, "name_match": score,
            "matches": not problems, "note": "; ".join(problems) or "Name and country agree."}
