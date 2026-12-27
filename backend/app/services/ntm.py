"""Non-tariff measures (SPS, TBT, inspection, licences...) that an importer applies to a product's sector."""
from sqlalchemy.orm import Session

from app.db.models import NtmProfile

# WITS/UNCTAD product sectors by HS chapter
_SECTOR_BY_CHAPTER = (
    (5, "Animal"), (15, "Vegetable"), (24, "Food Products"), (26, "Minerals"), (27, "Fuels"), (38, "Chemicals"), (40, "Plastic or Rubber"),
    (43, "Hides and Skins"), (49, "Wood"), (63, "Textiles and Clothing"), (67, "Footwear"), (71, "Stone and Glass"), (83, "Metals"),
    (85, "Mach and Elec"), (89, "Transportation"), (99, "Miscellaneous"),
)
NTM_LABELS = {
    "A": "sanitary/phytosanitary rules (health certificates, inspection, registration)",
    "B": "technical standards, labelling and conformity assessment",
    "C": "pre-shipment inspection and other formalities",
    "E": "import licences, quotas or prohibitions",
}
# Sanitary/phytosanitary rules only make sense for biological products; the source repeats blanket measures across every sector
SPS_SECTORS = {"Animal", "Vegetable", "Food Products", "Hides and Skins", "Wood"}
SHOW_FROM_PCT = 25.0  # only mention a measure type that touches at least a quarter of the sector's products


def sector_for_hs(hs_code: str) -> str | None:
    try:
        chapter = int(hs_code[:2])
    except ValueError:
        return None
    return next((name for last, name in _SECTOR_BY_CHAPTER if chapter <= last), None)


def ntm_warning(db: Session, dest: str, hs_code: str) -> str | None:
    sector = sector_for_hs(hs_code)
    if not sector:
        return None
    rows = {r.ntm_code: r for r in db.query(NtmProfile).filter(NtmProfile.importer_iso2 == dest, NtmProfile.sector == sector)}
    hits = [(c, rows[c]) for c in NTM_LABELS
            if c in rows and (rows[c].frequency_pct or 0) >= SHOW_FROM_PCT and (c != "A" or sector in SPS_SECTORS)]
    if not hits:
        return None
    parts = "; ".join(f"{NTM_LABELS[c]}: {r.frequency_pct:.0f}% of {sector.lower()} products" for c, r in hits)
    year = max((r.data_year or 0) for _, r in hits)
    return (
        f"Non-tariff requirements: {dest} applies {parts}. These are sector-level shares from UNCTAD TRAINS ({year or 'older'} data), not a ruling on your "
        "product, and rules may have changed. Check the importer's current requirements for your HS code before shipping."
    )


_REMEDY_LABEL = {"ANTIDUMPING": "anti-dumping duty", "COUNTERVAIL": "countervailing (anti-subsidy) duty", "ADDITIONAL": "additional duty"}


def remedy_warnings(db: Session, dest: str, origin: str, hs_code: str) -> list[str]:
    """Trade-remedy duties are charged on top of the tariff and are not in the duty figure."""
    from app.db.models import TradeRemedy
    from app.services.wits import EU27

    area = "EU" if dest in EU27 else dest if dest == "GB" else None
    if area is None:
        return []
    out = []
    for r in db.query(TradeRemedy).filter(TradeRemedy.importer_area == area, TradeRemedy.origin_iso2 == origin, TradeRemedy.hs_code == hs_code[:6]):
        if r.min_pct is None:
            size = "a specific amount per unit or tonne"
        elif r.max_pct and r.max_pct != r.min_pct:
            size = f"{r.min_pct:g}% to {r.max_pct:g}% depending on the exporting company (the highest rate applies to companies not named in the regulation)"
        else:
            size = f"{(r.max_pct or 0):g}%"
        if r.has_specific_duty and r.min_pct is not None:
            size += ", or an amount per unit or tonne for some companies"
        out.append(
            f"{'UK' if area == 'GB' else 'EU'} {_REMEDY_LABEL.get(r.kind, r.kind.lower())} in force on {origin} origin goods of this HS code: {size} ({r.legal_base or 'see the tariff'}). It is charged on top of the "
            f"tariff and is NOT included in the duty or landed cost shown. It covers {r.cn_codes} commodity code(s) under this HS6, so check your exact 10-digit code in the {'UK Trade Tariff' if area == 'GB' else 'TARIC'}."
        )
    return out


def quota_warning(db: Session, dest: str, origin: str, hs_code: str) -> str | None:
    """EU tariff quotas give a lower duty until a fixed volume is used up. The balance changes daily, so it is never priced."""
    from app.db.models import TariffQuota
    from app.services.wits import EU27

    if dest not in EU27 or origin in EU27:
        return None
    rows = (db.query(TariffQuota).filter(TariffQuota.importer_area == "EU", TariffQuota.origin_iso2.in_((origin, "**")), TariffQuota.hs_code == hs_code[:6])
            .order_by(TariffQuota.origin_iso2.desc(), TariffQuota.order_number).all())
    if not rows:
        return None
    first = ", ".join(f"{r.order_number} ({r.in_quota_duty or 'see TARIC'})" for r in rows[:3])
    more = f" and {len(rows) - 3} more" if len(rows) > 3 else ""
    return (f"EU tariff quota: a lower duty may be available for {origin} goods of this HS code while the quota lasts. Order number {first}{more}. It is NOT used in the "
            "duty shown: quotas can cover only some 10-digit codes, may need a licence or certificate, and run out. Check the balance on the Commission's quota page.")
