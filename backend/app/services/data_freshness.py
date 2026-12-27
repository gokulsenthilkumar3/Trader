"""How old each loaded dataset is, against how often it should be refreshed. Reports only; never changes data."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session

from app.db.models import DataSource

# (label, DataSource id, refresh at least every N days, command that reloads it)
DATASETS: list[tuple[str, str, int, str]] = [
    ("Applied MFN tariffs (World Bank WITS)", "WITS_TRAINS", 400, "uv run python -m scripts.ingest_wits_tariffs --refresh"),
    ("EU preferential duties (TARIC)", "EU_TARIC", 45, "uv run python -m scripts.ingest_eu_taric --download"),
    ("Sanctions lists (OFAC, UN)", "SANCTIONS_LISTS", 14, "uv run python -m scripts.ingest_sanctions_lists"),
    ("Exchange rates", "OPEN_ER_API_FX", 3, "refreshed automatically by the API when stale"),
    ("Observed US freight (Census)", "US_CENSUS_IMPORT_CHARGES", 500, "uv run python -m scripts.ingest_us_freight --download <year>"),
    ("Bilateral trade flows (CEPII BACI)", "CEPII_BACI", 500, "uv run python -m scripts.ingest_baci --zip <BACI zip>"),
    ("Country VAT/GST rates", "VAT_VATESTIMATOR", 120, "uv run python -m scripts.ingest_country_reference"),
    ("Country tariff mean, import share, customs efficiency (World Bank)", "WORLD_BANK_WDI_COUNTRY_REF", 400, "uv run python -m scripts.ingest_country_reference"),
    ("Non-tariff measures by sector (UNCTAD TRAINS)", "UNCTAD_TRAINS_NTM", 700, "uv run python -m scripts.ingest_ntm"),
    ("EU anti-dumping and countervailing duties (TARIC)", "EU_TARIC_TRADE_REMEDIES", 45, "uv run python -m scripts.ingest_trade_remedies --download"),
    ("UK anti-dumping and countervailing duties (UK Trade Tariff)", "UK_TRADE_TARIFF_REMEDIES", 60, "uv run python -m scripts.scan_uk_remedies out.jsonl; then uv run python -m scripts.ingest_trade_remedies --uk-scan out.jsonl"),
]


def parse_as_of(text: str) -> date | None:
    t = (text or "").strip()
    try:
        if len(t) == 4 and t.isdigit():
            return date(int(t), 12, 31)  # a year-only label: assume it ended on 31 December
        return datetime.fromisoformat(t[:10]).date()
    except ValueError:
        return None


def freshness(db: Session, today: date | None = None) -> list[dict]:
    today = today or date.today()
    out = []
    for label, source_id, max_days, command in DATASETS:
        row = db.get(DataSource, source_id)
        as_of = parse_as_of(row.retrieved_at) if row else None
        age = (today - as_of).days if as_of else None
        status = "missing" if as_of is None else "stale" if age > max_days else "fresh"
        out.append({"dataset": label, "source_id": source_id, "as_of": as_of.isoformat() if as_of else None, "age_days": age,
                    "refresh_every_days": max_days, "status": status, "reload_with": command})
    return out
