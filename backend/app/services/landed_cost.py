from datetime import date
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Country, FreightLane, ObservedFreight, HSCode, MfnTariff, PreferentialTariff, TariffRate, TradeAgreement, TradeObservation
from app.schemas.trade import (
    LandedCostLineItem,
    LandedCostRequest,
    LandedCostResponse,
)
from app.services.external_data import format_source_label, get_fx_multiplier, get_fx_timestamp, request_memo
from app.services.wits import EU27

FREIGHT_USD_PER_KG_BY_DEST: dict[str, float] = {
    "AE": 0.22,
    "OM": 0.24,
    "SG": 0.26,
    "VN": 0.28,
    "JP": 0.34,
    "KR": 0.35,
    "AU": 0.38,
    "DE": 0.42,
    "NL": 0.42,
    "FR": 0.43,
    "IT": 0.43,
    "GB": 0.44,
    "CH": 0.48,
    "US": 0.52,
    "CA": 0.54,
    "MX": 0.55,
    "BR": 0.58,
}


# Importers whose customs value leaves out international freight and insurance; everywhere else duty is charged on CIF.
# US 19 USC 1401a(b)(4)(A) (Puerto Rico is US customs territory), Canada CBSA D13-3-3, Australia ABF, New Zealand Customs, South Africa SARS.
DUTY_ON_FOB = {"US", "PR", "CA", "AU", "NZ", "ZA"}

# Territories that sit inside another customs area and apply its tariff (customs-union / customs-territory facts).
CUSTOMS_AREA_OF: dict[str, str] = {
    "PR": "US",  # Puerto Rico is in the US customs territory
    "GF": "FR", "GP": "FR", "MQ": "FR", "RE": "FR", "YT": "FR", "MF": "FR",  # French overseas departments: EU customs union
    "MC": "FR", "SM": "IT", "AD": "FR", "AX": "FI",  # Monaco, San Marino, Andorra (goods) and Aland: EU customs union
    "IM": "GB", "JE": "GB", "GG": "GB",  # Isle of Man and the Channel Islands: UK customs area
    "SJ": "NO",
}


LOW_VALUE_USD = 1000  # below this, de minimis (low-value) relief may apply in some destinations


def customs_area(dest: str) -> str:
    return CUSTOMS_AREA_OF.get(dest.upper(), dest.upper())


def _is_schedule_active_on(effective_from: str | None, effective_to: str | None, ref_date_iso: str) -> bool:
    if effective_from and effective_from.strip() and effective_from.strip() > ref_date_iso:
        return False
    if effective_to and effective_to.strip() and effective_to.strip() < ref_date_iso:
        return False
    return True



def _lane_preference(db: Session, origin: str, dest: str, hs_code: str) -> PreferentialTariff | None:
    """Lane (importer, exporter, HS6) tariff from WITS, cached incl. 'no preference' outcomes."""
    from app.services.wits import EU27

    if dest in EU27:  # the EU applies one tariff: official TARIC preferences (all 27 member states)
        eu = (db.query(PreferentialTariff)
              .filter(PreferentialTariff.importer_iso2 == "EU", PreferentialTariff.exporter_iso2 == origin,
                      PreferentialTariff.hs_code == hs_code).first())
        if eu:
            return eu
    cached = (
        db.query(PreferentialTariff)
        .filter(PreferentialTariff.importer_iso2 == dest, PreferentialTariff.exporter_iso2 == origin,
                PreferentialTariff.hs_code == hs_code)
        .first()
    )
    # Live WITS lookups are for single-lane calculations only; bulk rankings (158+ markets) must stay offline.
    if cached or not settings.enable_live_external_fetch or not db.info.get("allow_live_lane_lookup"):
        return cached
    from app.services import gov_tariffs, wits

    # GB and US publish official preferential rates through keyless APIs; WITS has no recent preference data for them.
    gov = gov_tariffs.fetch(dest, origin, hs_code) if dest in ("GB", "US") else None
    if gov is not None:
        row = PreferentialTariff(importer_iso2=dest, exporter_iso2=origin, hs_code=hs_code, year=gov.year, tariff_type=gov.tariff_type,
                                 avg_pct=gov.avg, min_pct=gov.min, max_pct=gov.max, source_id=gov.source_id,
                                 retrieved_at=date.today().isoformat(), notes=gov.notes)
        db.add(row)
        db.commit()
        return row

    imp = db.query(Country).filter(Country.iso2 == dest).first()
    exp = db.query(Country).filter(Country.iso2 == origin).first()
    if not imp or not exp or not imp.m49_code or not exp.m49_code:
        return None
    reporter = wits.EU_REPORTER if dest in wits.EU27 else wits.wits_code(dest, imp.m49_code)
    partner = wits.EU_REPORTER if origin in wits.EU27 else wits.wits_code(origin, exp.m49_code)
    try:
        obs = [o for o in wits.fetch(reporter, partner, hs_code, "reported", start=2019, end=2023,
                                       timeout=settings.external_http_timeout_sec, attempts=1) if o.partner == partner]
        obs.sort(key=lambda o: (o.tariff_type != "PREF", -o.year))  # a preferential observation wins over MFN
    except Exception:
        return None  # transient failure: do not cache, fall back to MFN this time
    pref = obs[0] if obs else None
    row = PreferentialTariff(
        importer_iso2=dest, exporter_iso2=origin, hs_code=hs_code,
        year=pref.year if pref else None,
        tariff_type=pref.tariff_type if pref else "MFN",
        avg_pct=pref.avg if pref else None, min_pct=pref.min if pref else None, max_pct=pref.max if pref else None,
        retrieved_at=date.today().isoformat(),
    )
    db.add(row)
    db.commit()
    return row


def resolve_effective_tariff_with_meta(
    db: Session,
    origin: str,
    dest: str,
    hs_code: str,
    apply_preferential_fta: bool,
) -> tuple[float, float, str | None, str | None, str, str, str, str, str, str]:
    """Return tariff rates + provenance enforcing active effective_from/effective_to windows."""
    return request_memo(
        db, ("tariff", origin.upper(), dest.upper(), hs_code, apply_preferential_fta),
        lambda: _resolve_effective_tariff_with_meta(db, origin, dest, hs_code, apply_preferential_fta),
    )


def _resolve_effective_tariff_with_meta(
    db: Session,
    origin: str,
    dest: str,
    hs_code: str,
    apply_preferential_fta: bool,
) -> tuple[float, float, str | None, str | None, str, str, str, str, str, str]:
    today_iso = date.today().isoformat()
    candidates = (
        db.query(TariffRate)
        .filter(
            TariffRate.exporter_iso2 == origin.upper(),
            TariffRate.importer_iso2 == dest.upper(),
            TariffRate.hs_code == hs_code,
            TariffRate.is_active.is_(True),
        )
        .order_by(TariffRate.version.desc())
        .all()
    )
    tariff = next(
        (t for t in candidates if _is_schedule_active_on(t.effective_from, t.effective_to, today_iso)),
        None,
    )
    if not tariff:
        mfn_row = (
            db.query(MfnTariff)
            .filter(MfnTariff.importer_iso2 == dest.upper(), MfnTariff.hs_code == hs_code)
            .first()
        )
        area = customs_area(dest)
        if not mfn_row and area != dest.upper():
            mfn_row = db.query(MfnTariff).filter(MfnTariff.importer_iso2 == area, MfnTariff.hs_code == hs_code).first()
        if mfn_row:
            effective = mfn_row.avg_pct
            agreement_name = agreement_status = None
            eligibility = "mfn_applied_hs6_average"
            if apply_preferential_fta:
                pref = _lane_preference(db, origin.upper(), area, hs_code)
                if pref and pref.tariff_type == "PREF" and pref.avg_pct is not None and pref.avg_pct < effective:
                    effective = pref.avg_pct
                    agreement_name = {"EU_TARIC": "Preferential tariff (EU TARIC, DG TAXUD)", "UK_TRADE_TARIFF": "Preferential scheme (UK Trade Tariff, gov.uk)",
                                      "US_HTS_USITC": "Preferential programme (US HTS special column, USITC)"}.get(
                        pref.source_id, "Preferential scheme (per WITS/TRAINS lane data)")
                    agreement_status = "in_force"
                    eligibility = "verify_origin_rule"
            src = mfn_row.source_id
            return (
                round(mfn_row.avg_pct, 2), round(effective, 2), agreement_name, agreement_status, eligibility,
                "official", src,
                (f"{dest.upper()} is inside the {area} customs area and applies its tariff. " if area != dest.upper() else "")
                + f"World Bank WITS/TRAINS applied tariff, HS6 simple average of national lines ({mfn_row.year}); "
                f"range {mfn_row.min_pct if mfn_row.min_pct is not None else '?'}-{mfn_row.max_pct if mfn_row.max_pct is not None else '?'}%",
                mfn_row.retrieved_at, str(mfn_row.year),
            )
        dest_country = db.query(Country).filter(Country.iso2 == dest.upper()).first()
        fallback_mfn = dest_country.applied_tariff_mean_pct if dest_country else 5.0
        ret = dest_country.last_updated if dest_country else ""
        src_id = "WORLD_BANK_WDI_APPLIED_MEAN"
        return (
            round(fallback_mfn, 2),
            round(fallback_mfn, 2),
            None,
            None,
            "mfn_country_mean_fallback",
            "official_fallback",
            src_id,
            format_source_label(db, src_id, "WDI_COUNTRY_MEAN", ret),
            ret,
            "",
        )

    agreement_name = None
    agreement_status = None
    effective_from = tariff.effective_from or ""
    if tariff.agreement_id:
        ag = db.query(TradeAgreement).filter(TradeAgreement.id == tariff.agreement_id).first()
        if ag:
            agreement_name = ag.name
            agreement_status = ag.status
            if not effective_from:
                effective_from = ag.effective_date

    effective = tariff.mfn_duty_pct
    if (
        apply_preferential_fta
        and tariff.preferential_duty_pct is not None
        and agreement_status == "in_force"
    ):
        effective = tariff.preferential_duty_pct

    effective += tariff.anti_dumping_or_safeguard_pct
    src_id = tariff.source_id or tariff.source
    return (
        tariff.mfn_duty_pct,
        round(effective, 2),
        agreement_name,
        agreement_status,
        tariff.eligibility_status,
        tariff.data_status,
        src_id,
        format_source_label(db, src_id, tariff.data_status, tariff.retrieved_at),
        tariff.retrieved_at,
        effective_from,
    )


def resolve_effective_tariff(
    db: Session,
    origin: str,
    dest: str,
    hs_code: str,
    apply_preferential_fta: bool,
) -> tuple[float, float, str | None, str | None, str]:
    mfn, eff, ag_name, ag_status, elig, *_ = resolve_effective_tariff_with_meta(
        db, origin, dest, hs_code, apply_preferential_fta
    )
    return mfn, eff, ag_name, ag_status, elig


# Measured on US Census import charges (2025, same product, many origins): $/kg grows far less than in proportion to
# distance. Weighted within-product regression of ln($/kg) on ln(distance to the US): sea 0.25 (1,534 products,
# 23,776 country-product cells), air 0.33 (199 products, 2,610 cells).
DISTANCE_ELASTICITY = {"SEA": 0.25, "AIR": 0.33}


def _origin_distance_scale(db: Session, origin: str, dest: str, mode: str = "SEA") -> float | None:
    """Benchmark rates are per destination (calibrated on an India origin); scale by (relative distance)^elasticity, bounded 0.6x to 1.8x."""
    from app.db.models import Country
    from app.services.routes_service import haversine_km

    def coords(iso2: str):
        c = request_memo(db, ("coords", iso2), lambda: db.query(Country).filter(Country.iso2 == iso2).first())
        return (c.latitude, c.longitude) if c and c.latitude is not None and c.longitude is not None else None

    if origin == "IN":
        return 1.0
    o, d, ref = coords(origin), coords(dest), coords("IN")
    if not (o and d and ref):
        return None
    base = haversine_km(*ref, *d)
    if base < 300:
        return None
    return max(0.6, min(1.8, (haversine_km(*o, *d) / base) ** DISTANCE_ELASTICITY[mode]))


def calculate_landed_cost(db: Session, req: LandedCostRequest) -> LandedCostResponse:
    """Calculate landed cost across Incoterms 2020 with ICC 110% CIF insurance and VAT excluded from landed cost."""
    origin = req.origin_country.upper()
    dest = req.destination_country.upper()

    dest_country = request_memo(db, ("country", dest), lambda: db.query(Country).filter(Country.iso2 == dest).first())
    hs = request_memo(db, ("hs", req.hs_code), lambda: db.query(HSCode).filter(HSCode.code == req.hs_code).first())
    obs = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.reporter_iso2 == dest,
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.flow == "IMPORT",
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.period.desc())
        .first()
    )

    warnings: list[str] = []
    from app.services.restrictions import get_restriction, load_registry

    for role, iso in (("destination", dest), ("origin", origin)):
        sanction = get_restriction(iso)
        if sanction:
            kind = {"embargo": "is under a comprehensive embargo", "sectoral": "is under sectoral sanctions", "targeted": "has targeted sanctions"}[sanction.level]
            warnings.append(
                f"Sanctions: the {role} ({iso}) {kind} ({', '.join(sanction.regimes)}). {sanction.summary} "
                f"This price is not an offer to trade; confirm licensing with counsel (screening registry reviewed {load_registry().last_reviewed})."
            )
    from app.services.ntm import ntm_warning, quota_warning, remedy_warnings

    if req.quantity * req.unit_factory_cost_usd < LOW_VALUE_USD and dest != origin:
        warnings.append(
            f"Small consignment (under US${LOW_VALUE_USD:,}): some countries waive duty or VAT on low-value parcels (for example the UK below GBP 135 for duty and Australia below "
            "AUD 1,000), while the US suspended its USD 800 exemption in August 2025 and the EU has replaced its EUR 150 relief with a per-item charge. This quote applies "
            "full duty and VAT. Thresholds change often, so confirm the current rule with the destination's customs authority."
        )
    warnings.extend(remedy_warnings(db, dest, origin, req.hs_code))
    quota_note = quota_warning(db, dest, origin, req.hs_code)
    if quota_note:
        warnings.append(quota_note)
    ntm_note = ntm_warning(db, dest, req.hs_code)
    if ntm_note:
        warnings.append(ntm_note)
    if dest in ("US", "PR"):
        warnings.append(
            "Duty shown is the base US tariff (HTS general or special-programme rate). Additional US duties - Section 232 and 301 measures and "
            "any country-specific orders listed in HTS chapter 99 - are NOT included and can add substantially for some products and origins. "
            "Confirm the all-in rate with a licensed customs broker."
        )
        us_row = _lane_preference(db, origin, "US", req.hs_code)
        if us_row is not None and us_row.notes:
            warnings.append(
                f"The official US tariff footnotes for this product cite additional-duty provisions ({us_row.notes}) in HTS chapter 99. "
                "Their rates are not added here; check them for your origin."
            )
    if not dest_country:
        warnings.append(f"Destination {dest} not in reference catalog; using 15% default VAT.")
    vat_pct = dest_country.standard_vat_pct if dest_country else 15.0
    sourced = (dest_country.field_sources or {}) if dest_country else {}
    if dest_country and "standard_vat_pct" not in sourced:
        warnings.append(
            f"No verified VAT/GST rate is on file for {dest_country.name}; {vat_pct:g}% is a placeholder, so the import-tax line may be wrong. "
            "Confirm the rate with a local broker."
        )

    product_total = req.quantity * req.unit_factory_cost_usd
    total_weight_kg = req.quantity * req.unit_weight_kg
    packaging_total = (
        req.export_packaging_total_usd
        if req.export_packaging_total_usd is not None
        else round(product_total * 0.03, 2)
    )
    inland_total = (
        req.inland_freight_total_usd
        if req.inland_freight_total_usd is not None
        else round(max(120.0, total_weight_kg * 0.08), 2)
    )
    docs_total = req.export_docs_total_usd if req.export_docs_total_usd is not None else 180.0

    # Lookup DB freight lane first, fallback to benchmark table
    lane = request_memo(
        db, ("lane", origin, dest, req.freight_mode),
        lambda: db.query(FreightLane)
        .filter(FreightLane.origin_iso2 == origin, FreightLane.destination_iso2 == dest, FreightLane.mode == req.freight_mode)
        .first(),
    )
    if lane:
        freight_rate = lane.rate_per_kg_usd
        min_freight = lane.min_charge_usd
        freight_src_id = lane.source_id
        freight_date = lane.updated_at
    else:
        mode_mult = {"SEA_FCL": 1.0, "SEA_LCL": 1.25, "AIR": 4.8}[req.freight_mode]
        freight_rate = FREIGHT_USD_PER_KG_BY_DEST.get(dest, 0.45) * mode_mult
        scale = _origin_distance_scale(db, origin, dest, "AIR" if req.freight_mode == "AIR" else "SEA")
        if scale is not None and abs(scale - 1.0) > 0.01:
            freight_rate *= scale
            warnings.append(
                f"Freight estimated from the benchmark for {dest}, scaled x{scale:.2f} for the {origin}→{dest} distance "
                f"relative to the India→{dest} lane the benchmark reflects (cost per kg rises only about distance^0.25 by sea, measured on US import data). Get a forwarder quote before committing."
            )
        elif scale is None and origin != "IN":
            warnings.append(f"Freight benchmark for {dest} reflects an India origin and could not be adjusted for {origin} (no coordinates). Treat as rough.")
        min_freight = 350.0
        freight_src_id = "TRADEBRIDGE_FREIGHT_BENCHMARK"
        freight_date = ""

    intl_src_id, intl_date, observed = freight_src_id, freight_date, None
    if dest == "US" and req.international_freight_total_usd is None:
        # Real shipping charges paid on US imports (US Census): beats the benchmark for lanes into the US.
        observed = (db.query(ObservedFreight)
                    .filter(ObservedFreight.origin_iso2 == origin, ObservedFreight.hs_code == req.hs_code[:6],
                            ObservedFreight.mode == ("AIR" if req.freight_mode == "AIR" else "SEA"))
                    .first())
        if observed:
            freight_rate, intl_src_id, intl_date = observed.usd_per_kg, observed.source_id, str(observed.year)

    base_intl_freight = (
        req.international_freight_total_usd
        if req.international_freight_total_usd is not None
        else round(max(min_freight, total_weight_kg * freight_rate), 2)
    )
    intl_freight_total = round(base_intl_freight * (1.0 + req.freight_sensitivity_pct / 100.0), 2)
    if observed:
        warnings.append(
            f"International freight is the observed {observed.year} average for US imports of HS {observed.hs_code} from {origin} by "
            f"{'air' if observed.mode == 'AIR' else 'sea'}: ${observed.usd_per_kg:.2f}/kg ({observed.weight_kg / 1000:,.0f} t shipped, charges "
            f"{observed.charges_pct_of_value:.1f}% of value; includes insurance and related import charges). Your quote will differ; "
            f"enter it in 'International freight total' to replace this."
        )
    elif req.international_freight_total_usd is None:
        band = 0.25 if req.freight_mode == "AIR" else 0.35  # spot freight swings widely; there is no free live rate index
        warnings.append(
            f"International freight is a benchmark estimate (${intl_freight_total:,.0f}); real quotes for this lane commonly fall "
            f"between ${intl_freight_total * (1 - band):,.0f} and ${intl_freight_total * (1 + band):,.0f}. Enter your forwarder's quote "
            f"in 'International freight total' to replace it."
        )

    fob_total = product_total + packaging_total + inland_total + docs_total
    cfr_total = fob_total + intl_freight_total

    # ICC Marine Cargo Insurance: default 110% of CIF value
    rate = req.insurance_pct_of_cif / 100.0
    if req.insurance_total_usd is not None:
        insurance_total = round(req.insurance_total_usd, 2)
        ins_method = f"User override (${insurance_total:,.2f})"
    elif req.insurance_base == "110_CIF":
        denom_f = max(0.01, 1.0 - 1.10 * rate)
        insurance_total = round(cfr_total * (1.10 * rate) / denom_f, 2)
        ins_method = f"{req.insurance_pct_of_cif}% of 110% CIF (ICC Clause)"
    elif req.insurance_base == "100_CIF":
        denom_f = max(0.01, 1.0 - rate)
        insurance_total = round(cfr_total * rate / denom_f, 2)
        ins_method = f"{req.insurance_pct_of_cif}% of 100% CIF"
    else:
        insurance_total = round(cfr_total * rate, 2)
        ins_method = f"{req.insurance_pct_of_cif}% of CFR"

    cif_total = cfr_total + insurance_total

    (
        mfn_pct,
        effective_duty_pct,
        ag_name,
        ag_status,
        _elig,
        tariff_status,
        tariff_source_id,
        tariff_source_label,
        tariff_retrieved,
        _eff_from,
    ) = resolve_effective_tariff_with_meta(
        db, origin, dest, req.hs_code, req.apply_preferential_fta
    )

    if tariff_source_id == "WORLD_BANK_WDI_APPLIED_MEAN" and dest_country and "applied_tariff_mean_pct" not in sourced:
        warnings.append(
            f"No product-level tariff schedule and no sourced country average are on file for {dest_country.name}; "
            f"{mfn_pct:g}% is a placeholder. Confirm the duty before quoting."
        )
    if req.apply_preferential_fta and ag_status == "signed_pending_ratification":
        warnings.append(
            f"{ag_name} is signed but awaiting ratification; MFN rate ({mfn_pct}%) applies until ratified."
        )
    elif req.apply_preferential_fta and ag_status == "in_force" and effective_duty_pct < mfn_pct:
        warnings.append(
            f"Preferential {effective_duty_pct}% rate applied under {ag_name}; valid Certificate of Origin is mandatory."
        )

    duty_basis = "FOB" if dest in DUTY_ON_FOB else "CIF"
    duty_value = fob_total if duty_basis == "FOB" else cif_total
    customs_duty_total = round(duty_value * (effective_duty_pct / 100.0), 2)
    additional_duty_total = round(duty_value * (req.additional_duty_pct / 100.0), 2)
    if additional_duty_total:
        warnings.append(f"An additional duty of {req.additional_duty_pct:g}% that you entered is included. Check that it applies to your exact product, origin and exporter.")

    cbam_total = 0.0
    if hs and hs.cbam_covered and dest in EU27:
        tonnes = total_weight_kg / 1000.0
        intensity = (
            req.verified_emissions_tco2_per_ton
            if req.verified_emissions_tco2_per_ton is not None
            else hs.cbam_default_intensity_tco2_per_ton
        )
        eur_fx = get_fx_multiplier(db, "EUR") or 0.926
        usd_per_eur = 1.0 / eur_fx if eur_fx > 0 else 1.08
        cbam_total = round(tonnes * intensity * req.cbam_carbon_price_eur_per_ton * usd_per_eur, 2)
        warnings.append(
            "CBAM does not apply to an importer whose covered goods stay at or below 50 tonnes a year in total; if that is your buyer, leave this cost out."
        )
        if req.verified_emissions_tco2_per_ton is None:
            warnings.append(
                f"EU CBAM default emissions ({hs.cbam_default_intensity_tco2_per_ton} tCO2e/t) used; verified MRV data can cut carbon cost."
            )

    dest_clearance_total = (
        req.destination_clearance_total_usd
        if req.destination_clearance_total_usd is not None
        else round(max(220.0, cif_total * 0.015), 2)
    )

    estimated = []
    if req.international_freight_total_usd is None:
        estimated.append("international freight" + (" (lane rate from DB)" if lane else " (generic benchmark per kg, NOT a carrier quote)"))
    if req.export_packaging_total_usd is None:
        estimated.append("export packaging (3% of goods value)")
    if req.inland_freight_total_usd is None:
        estimated.append("origin inland freight")
    if req.export_docs_total_usd is None:
        estimated.append("export documentation (flat $180)")
    if req.destination_clearance_total_usd is None:
        estimated.append("destination clearance (1.5% of CIF, min $220)")
    if estimated:
        warnings.append(
            "Estimated, not quoted: " + "; ".join(estimated) + ". Enter your forwarder/broker quotes to replace these before committing to a price."
        )

    if req.apply_preferential_fta and not ag_name:
        from app.db.models import PreferentialPartner

        covered = request_memo(db, ("pref-cov", dest), lambda: db.query(PreferentialPartner.importer_iso2).filter(PreferentialPartner.importer_iso2 == dest).first() is not None)
        if not covered:
            warnings.append(
                f"No preferential-tariff data on file for {dest}. The duty shown is the standard (MFN) rate; if a trade agreement between "
                f"{origin} and {dest} applies, the real duty may be lower. Ask your customs broker for the preferential rate and certificate-of-origin rules."
            )

    # Recoverable import VAT is a cash-flow item, NEVER added into total_landed_cost_usd
    all_duty_total = customs_duty_total + additional_duty_total
    if dest == "CA":  # CBSA: GST on the duty-paid value, which leaves out international freight
        vat_base, vat_basis = fob_total + all_duty_total, "FOB + Duty"
    elif dest == "ZA":  # SARS added tax value: customs value + 10% (not for customs-union origins) + duty
        uplift = 1.0 if origin in {"BW", "LS", "NA", "SZ"} else 1.1
        vat_base, vat_basis = fob_total * uplift + all_duty_total, "FOB + Duty" if uplift == 1.0 else "FOB + 10% + Duty"
    else:
        vat_base, vat_basis = cif_total + all_duty_total, "CIF + Duty"
    recoverable_vat_total = round(vat_base * (vat_pct / 100.0), 2)

    economic_landed_total = round(
        cif_total + customs_duty_total + additional_duty_total + cbam_total + dest_clearance_total,
        2,
    )

    # Under FCA the seller hands over to the buyer's carrier inland; the rest of the way to the port is the buyer's cost.
    inland_after_handover = round(inland_total * 0.4, 2) if req.incoterm == "FCA" else 0.0
    incoterm_quote_map = {
        "EXW": product_total + packaging_total,
        "FCA": fob_total - inland_after_handover,
        "FOB": fob_total,
        "CFR": cfr_total,
        "CIF": cif_total,
        "DAP": cif_total + dest_clearance_total,
        "DDP": cif_total + customs_duty_total + additional_duty_total + cbam_total + dest_clearance_total,
    }
    quoted_total = round(incoterm_quote_map[req.incoterm], 2)

    # Clear provenance of benchmark selling price (no fabricated markups)
    if req.target_buyer_selling_price_usd is not None:
        benchmark_buyer_unit = round(req.target_buyer_selling_price_usd, 2)
        benchmark_price_source = "USER_INPUT"
        benchmark_price_source_label = "User target selling price"
    elif obs and (obs.quantity > 0 or obs.net_weight_kg > 0):
        denom = obs.quantity if obs.quantity > 0 else obs.net_weight_kg
        benchmark_buyer_unit = round(obs.trade_value_usd / denom, 2)
        benchmark_price_source = "UN_COMTRADE_UNIT_VALUE"
        benchmark_price_source_label = f"UN Comtrade {obs.period} {dest} import avg unit value"
    else:
        benchmark_buyer_unit = 0.0
        benchmark_price_source = "NONE"
        benchmark_price_source_label = "No selling price entered (Comtrade unit value unavailable)"

    if benchmark_price_source != "NONE" and economic_landed_total > 0:
        gross_spread_total = round((benchmark_buyer_unit * req.quantity) - economic_landed_total, 2)
        gross_spread_pct = round((gross_spread_total / economic_landed_total) * 100.0, 1)
    else:
        gross_spread_total = 0.0
        gross_spread_pct = 0.0

    cur = req.display_currency.upper()
    base_fx = get_fx_multiplier(db, cur)
    fx = round(base_fx * (1.0 + req.fx_sensitivity_pct / 100.0), 6)
    fx_as_of = get_fx_timestamp(db, cur)

    freight_label = format_source_label(db, freight_src_id, "benchmark", freight_date)
    intl_label = format_source_label(db, intl_src_id, "observed" if observed else "benchmark", intl_date)
    vat_label = format_source_label(db, "COUNTRY_VAT_REGISTRY", "official", dest_country.last_updated if dest_country else "")

    raw_items = [
        ("Ex-Works Manufacturing Cost", product_total, True, "Base factory cost", "Factory input", "USER_INPUT", "User parameter"),
        ("Export Packaging", packaging_total, True, "Export-grade crating/palletizing", "3% ExW or override", "TRADEBRIDGE_PACKAGING", "Standard export packaging estimate"),
        ("Origin Inland Freight", inland_total - inland_after_handover, req.incoterm in {"FCA", "FOB", "CFR", "CIF", "DAP", "DDP"},
         "Factory to the buyer's carrier (60% of the inland leg)" if inland_after_handover else "Factory to origin port/terminal", "$0.08/kg or override", freight_src_id, freight_label),
        *([("Inland Freight After FCA Handover", inland_after_handover, False, "Buyer's carrier to origin port/terminal (40% of the inland leg)", "$0.08/kg or override", freight_src_id, freight_label)] if inland_after_handover else []),
        ("Export Clearance & Docs", docs_total, req.incoterm in {"FCA", "FOB", "CFR", "CIF", "DAP", "DDP"}, "Customs filing, CoO, bill of lading", "Flat export docs fee", freight_src_id, freight_label),
        ("International Ocean/Air Freight", intl_freight_total, req.incoterm in {"CFR", "CIF", "DAP", "DDP"}, f"{req.freight_mode} ({origin}->{dest})", f"${freight_rate:.2f}/kg ({req.freight_sensitivity_pct:+.0f}% sens.)", intl_src_id, intl_label),
        ("Marine Cargo Insurance", insurance_total, req.incoterm in {"CIF", "DAP", "DDP"}, ins_method, ins_method, "ICC_INSTITUTE_CARGO_CLAUSE", "ICC Marine Cargo Insurance Convention"),
        (f"Import Customs Duty ({effective_duty_pct}%)", customs_duty_total, req.incoterm == "DDP", ag_name or f"MFN tariff on {duty_basis} value", f"{effective_duty_pct}% × {duty_basis}", tariff_source_id, tariff_source_label),
        *([(f"Additional Duty ({req.additional_duty_pct:g}%)", additional_duty_total, req.incoterm == "DDP", "Entered by you", f"{req.additional_duty_pct:g}% × {duty_basis}", "USER_INPUT", "User parameter")] if additional_duty_total else []),
        ("EU CBAM Carbon Cost", cbam_total, req.incoterm == "DDP", "2026+ CBAM certificate estimate" if cbam_total > 0 else "Not applicable for HS/market", "Weight(t) × tCO2/t × EUR/t", tariff_source_id, tariff_source_label),
        ("Destination Port & Clearance", dest_clearance_total, req.incoterm in {"DAP", "DDP"}, "Brokerage, THC, local drayage", "1.5% CIF (min $220) or override", freight_src_id, freight_label),
    ]

    line_items = [
        LandedCostLineItem(
            component=name,
            scope="seller_quote" if included else "buyer_cost",
            total_usd=round(amt, 2),
            per_unit_usd=round(amt / req.quantity, 2),
            amount_display=round(amt * fx, 2),
            currency=cur,
            included_in_incoterm_quote=included,
            method=method,
            source_id=src_id,
            source_label=src_lbl,
            as_of=tariff_retrieved,
            note=note,
        )
        for name, amt, included, note, method, src_id, src_lbl in raw_items
    ]

    if req.include_recoverable_vat:
        line_items.append(
            LandedCostLineItem(
                component=f"Recoverable Import VAT / GST ({vat_pct}%)",
                scope="cash_flow_recoverable",
                total_usd=recoverable_vat_total,
                per_unit_usd=round(recoverable_vat_total / req.quantity, 2),
                amount_display=round(recoverable_vat_total * fx, 2),
                currency=cur,
                included_in_incoterm_quote=False,
                method=f"{vat_pct}% × ({vat_basis}) — Reclaimable border cash flow",
                source_id="COUNTRY_VAT_REGISTRY",
                source_label=vat_label,
                as_of=dest_country.last_updated if dest_country else "",
                note="Statutory border VAT/GST reclaimed on tax filing; excluded from total landed cost.",
            )
        )

    seller_direct_costs = round(sum(li.total_usd for li in line_items if li.scope == "seller_quote"), 2)
    buyer_leg_costs = round(sum(li.total_usd for li in line_items if li.scope == "buyer_cost"), 2)
    seller_summary = {
        "incoterm": req.incoterm,
        "quote_total_usd": quoted_total,
        "factory_cost_total_usd": round(product_total, 2),
        "seller_export_costs_total_usd": seller_direct_costs,
        "export_logistics_overhead_usd": round(seller_direct_costs - product_total, 2),
        "buyer_leg_costs_total_usd": buyer_leg_costs,
        "est_profit_usd": (
            round((req.target_buyer_selling_price_usd * req.quantity) - seller_direct_costs, 2)
            if req.target_buyer_selling_price_usd is not None
            else None
        ),
        "est_margin_pct": (
            round((((req.target_buyer_selling_price_usd * req.quantity) - seller_direct_costs) / (req.target_buyer_selling_price_usd * req.quantity)) * 100.0, 1)
            if req.target_buyer_selling_price_usd
            else None
        ),
    }

    req_docs = ["Commercial Invoice", "Packing List", "Bill of Lading / Air Waybill"]
    if ag_status == "in_force":
        req_docs.append(f"Electronic Certificate of Origin ({ag_name})")
    if cbam_total > 0:
        req_docs.append("EU CBAM Quarterly Emissions Report (MRV)")
    if dest == "US":
        req_docs.extend(["ISF 10+2 Pre-Arrival Filing", "UL / FCC Declaration"])
    elif dest in {"DE", "FR", "NL", "IT"}:
        req_docs.extend(["CE Technical File", "EORI Registration"])
    elif dest == "GB":
        req_docs.extend(["UKCA Conformity Mark", "UK EORI Number"])

    return LandedCostResponse(
        origin_country=origin,
        destination_country=dest,
        hs_code=req.hs_code,
        incoterm=req.incoterm,
        perspective=req.perspective,
        display_currency=cur,
        fx_rate_usd_to_display=fx,
        fx_rate_as_of=fx_as_of,
        quantity=req.quantity,
        quoted_price_total_usd=quoted_total,
        quoted_price_per_unit_usd=round(quoted_total / req.quantity, 2),
        total_landed_cost_usd=economic_landed_total,
        landed_cost_per_unit_usd=round(economic_landed_total / req.quantity, 2),
        recoverable_vat_total_usd=recoverable_vat_total,
        recoverable_vat_per_unit_usd=round(recoverable_vat_total / req.quantity, 2),
        recoverable_vat={
            "total_usd": recoverable_vat_total,
            "per_unit_usd": round(recoverable_vat_total / req.quantity, 2),
            "rate_pct": vat_pct,
            "recoverable": True,
            "cash_flow_only": True,
            "included_in_toggle": req.include_recoverable_vat,
            "source_label": vat_label,
            "note": f"Statutory {vat_pct}% import VAT/GST is paid at border clearance and reclaimed by VAT-registered importers; excluded from landed cost.",
        },
        seller_summary=seller_summary,
        cbam_total_usd=cbam_total,
        cbam_per_unit_usd=round(cbam_total / req.quantity, 2),
        applicable_duty_pct=effective_duty_pct,
        agreement_used=ag_name,
        tariff_data_status=tariff_status,
        tariff_source=tariff_source_id,
        tariff_source_label=tariff_source_label,
        tariff_retrieved_at=tariff_retrieved,
        benchmark_buyer_price_usd=benchmark_buyer_unit,
        benchmark_price_source=benchmark_price_source,
        benchmark_price_source_label=benchmark_price_source_label,
        estimated_gross_spread_total_usd=gross_spread_total,
        estimated_gross_spread_pct=gross_spread_pct,
        required_documents=req_docs,
        line_items=line_items,
        warnings=warnings,
    )
