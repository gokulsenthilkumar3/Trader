"""Name screening of companies against public sanctions lists (OFAC SDN + UN Security Council).

This is a screening AID: a hit means "a human must look", never "guilty", and no hit does not mean "clear". Lists
change daily; reload them often (scripts.ingest_sanctions_lists) and confirm against the official sources.
"""
from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import re
import time

from sqlalchemy.orm import Session

from app.db.models import SanctionsEntry

_SUFFIXES = {
    "ltd", "limited", "llc", "inc", "incorporated", "corp", "corporation", "co", "company", "gmbh", "ag", "sa", "sarl", "srl", "spa",
    "pvt", "private", "plc", "pte", "bv", "nv", "oy", "ab", "as", "llp", "lp", "the", "of", "and", "jsc", "ooo", "fze", "fzco", "fzc", "pjsc", "ojsc",
}
MATCH_THRESHOLD = 0.90


def normalize(name: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", name.lower().replace("&", " and "))
    return " ".join(t for t in s.split() if t not in _SUFFIXES)


_cache: dict = {"at": 0.0, "tokens": None}


def _index(db: Session) -> dict[str, list[tuple[str, str, str, str, str]]]:
    if _cache["tokens"] is not None and time.time() - _cache["at"] < 600:
        return _cache["tokens"]
    idx: dict[str, list] = defaultdict(list)
    for e in db.query(SanctionsEntry).all():
        row = (e.name_norm, e.name, e.source, e.country, e.programs)
        for tok in set(e.name_norm.split()):
            if len(tok) >= 4:
                idx[tok].append(row)
    _cache.update(at=time.time(), tokens=idx)
    return idx


def reset_cache() -> None:
    _cache.update(at=0.0, tokens=None)


def screen_name(db: Session, name: str, limit: int = 5) -> list[dict]:
    """Possible matches for a company name, strongest first. Empty means no match in the loaded lists."""
    norm = normalize(name)
    if len(norm) < 4:
        return []
    idx = _index(db)
    seen: dict[str, dict] = {}
    for tok in set(norm.split()):
        for cand_norm, cand_name, source, country, programs in idx.get(tok, ()):
            if cand_norm in seen:
                continue
            ratio = 1.0 if cand_norm == norm else SequenceMatcher(None, norm, cand_norm).ratio()
            if ratio >= MATCH_THRESHOLD:
                seen[cand_norm] = {"listed_name": cand_name, "list": source, "country": country, "programs": programs,
                                   "score": round(ratio, 2), "exact": ratio == 1.0}
    return sorted(seen.values(), key=lambda h: -h["score"])[:limit]
