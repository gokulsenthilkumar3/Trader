"""Fill latitude/longitude for countries the World Bank API has no capital location for (from a reviewed supplement file)."""
import json
from pathlib import Path

from app.db.database import SessionLocal
from app.db.models import Country

SUPPLEMENT = Path(__file__).resolve().parent.parent / "app" / "data" / "capital_coordinates_supplement.json"


def fill(db) -> int:
    coords = json.loads(SUPPLEMENT.read_text(encoding="utf-8"))["coordinates"]
    n = 0
    for iso2, (lat, lon) in coords.items():
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Bad coordinates for {iso2}")
        c = db.query(Country).filter(Country.iso2 == iso2).first()
        if c and (c.latitude is None or c.longitude is None):
            c.latitude, c.longitude = lat, lon
            n += 1
    db.commit()
    return n


if __name__ == "__main__":
    with SessionLocal() as db:
        print(f"Filled coordinates for {fill(db)} countries")
