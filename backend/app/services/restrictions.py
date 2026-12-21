"""Trade restriction / sanctions screening from a schema-validated reference file (not code)."""
from functools import lru_cache
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

_DATA = Path(__file__).resolve().parent.parent / "data" / "country_restrictions.json"


class CountryRestriction(BaseModel):
    iso2: str
    level: Literal["embargo", "sectoral", "targeted"]
    regimes: list[str]
    summary: str
    sources: list[str]


class RestrictionRegistry(BaseModel):
    schema_version: int
    last_reviewed: str
    disclaimer: str
    countries: list[CountryRestriction]


@lru_cache(maxsize=1)
def load_registry() -> RestrictionRegistry:
    return RestrictionRegistry.model_validate(json.loads(_DATA.read_text(encoding="utf-8")))


def get_restriction(iso2: str) -> CountryRestriction | None:
    iso = (iso2 or "").upper()
    return next((c for c in load_registry().countries if c.iso2 == iso), None)
