"""Indicative transport options between two countries, computed from real coordinates.

Honest scope: distances are great-circle between capital coordinates (World Bank), so they are indicative, not port-to-port.
Sea and air are modelled; road and rail are NOT, because they need a land-border and rail-network dataset we do not hold.
Every figure carries its method so the UI can say what it is.
"""
from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

from sqlalchemy.orm import Session

from app.db.models import Country, FreightLane

# World Bank / UN list of landlocked countries and territories (no sea coast).
LANDLOCKED = frozenset(
    "AF AD AM AT AZ BY BT BO BW BF BI CF TD CZ SZ ET HU XK KZ KG LA LS LI LU MW ML MD MN NP NE MK PY RW SM RS SK SS CH TJ TM UG UZ VA ZM ZW".split()
)

SEA_CIRCUITY = 1.35  # real sea lanes are longer than the great circle (coastlines, straits, canals)
SEA_KM_PER_DAY = 650.0  # ~14 knots service speed
SEA_PORT_DAYS = (6, 12)  # origin + destination handling, customs, waiting for a sailing
AIR_CIRCUITY = 1.08
AIR_KM_PER_DAY = 800.0 * 20  # 800 km/h, but only the flying hours of a day
AIR_HANDLING_DAYS = (2, 5)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    dphi, dl = p2 - p1, radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 6371.0 * 2 * asin(sqrt(a))


def _days(lo: float, hi: float) -> dict:
    return {"min": round(lo), "max": round(hi)}


def route_options(db: Session, origin: str, destination: str) -> dict:
    o = db.query(Country).filter(Country.iso2 == origin.upper()).first()
    d = db.query(Country).filter(Country.iso2 == destination.upper()).first()
    if not o or not d:
        raise LookupError("Unknown country")
    if o.iso2 == d.iso2:
        raise ValueError("Origin and destination are the same country")
    if None in (o.latitude, o.longitude, d.latitude, d.longitude):
        raise ValueError("No coordinates on file for one of the countries")
    km = haversine_km(o.latitude, o.longitude, d.latitude, d.longitude)

    lanes = {l.mode: l for l in db.query(FreightLane).filter(FreightLane.origin_iso2 == o.iso2, FreightLane.destination_iso2 == d.iso2).all()}
    def benchmark(mode: str):
        l = lanes.get(mode)
        return {"rate_per_kg_usd": l.rate_per_kg_usd, "min_charge_usd": l.min_charge_usd, "source": l.source_id} if l else None

    sea_km = km * SEA_CIRCUITY
    sea_travel = sea_km / SEA_KM_PER_DAY
    inland = [c.iso2 for c in (o, d) if c.iso2 in LANDLOCKED]
    options = [
        {
            "mode": "SEA", "label": "Sea freight (container)", "available": True,
            "distance_km": round(sea_km, -1), "transit_days": _days(sea_travel + SEA_PORT_DAYS[0], sea_travel + SEA_PORT_DAYS[1]),
            "notes": ([f"{', '.join(inland)} has no coast: add a truck or rail leg to a port in a neighbouring country, with extra transit and cost."] if inland else [])
                     + ["Distance is the capital-to-capital great circle x 1.35 for sea-lane detours. Real port pairs, canals and transhipment change it."],
            "benchmark": benchmark("SEA_FCL"),
        },
        {
            "mode": "AIR", "label": "Air freight", "available": True,
            "distance_km": round(km * AIR_CIRCUITY, -1),
            "transit_days": _days(km * AIR_CIRCUITY / AIR_KM_PER_DAY + AIR_HANDLING_DAYS[0], km * AIR_CIRCUITY / AIR_KM_PER_DAY + AIR_HANDLING_DAYS[1]),
            "notes": ["Fastest, typically several times the sea cost per kg. Includes airport handling and customs time."],
            "benchmark": benchmark("AIR"),
        },
        {
            "mode": "ROAD_RAIL", "label": "Road / rail", "available": False,
            "distance_km": None, "transit_days": None, "benchmark": None,
            "notes": ["Not modelled. It needs a land-border and rail-network dataset that TradeBridge does not hold yet; ask your forwarder for overland quotes."],
        },
    ]
    return {
        "origin": {"iso2": o.iso2, "name": o.name, "landlocked": o.iso2 in LANDLOCKED},
        "destination": {"iso2": d.iso2, "name": d.name, "landlocked": d.iso2 in LANDLOCKED},
        "great_circle_km": round(km, -1),
        "options": options,
        "method": "Indicative only: capital-to-capital great-circle distance and standard speeds. Not a booking, a schedule, or a quote.",
    }
