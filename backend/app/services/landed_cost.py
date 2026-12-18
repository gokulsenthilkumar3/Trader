from sqlalchemy.orm import Session

from app.db.models import Country, HSCode, TariffRate, TradeAgreement, TradeObservation
from app.schemas.trade import (
    DisplayCurrency,
    LandedCostLineItem,
    LandedCostRequest,
    LandedCostResponse,
)

FREIGHT_USD_PER_KG_BY_DEST: dict[str, float] = {
    "AE": 0.22,
    "OM": 0.24,
    "VN": 0.28,
    "JP": 0.34,
    "AU": 0.38,
    "DE": 0.42,
    "GB": 0.44,
    "CH": 0.48,
    "US": 0.52,
    "BR": 0.58,
}

USD_TO_DISPLAY_FX: dict[DisplayCurrency, float] = {
    "USD": 1.0,
    "INR": 84.75,
    "EUR": 0.926,
    "GBP": 0.787,
    "AED": 3.6725,
}


def resolve_effective_tariff_with_meta(
    db: Session,
    origin: str,
    dest: str,
    hs_code: str,
    apply_preferential_fta: bool,
) -> tuple[float, float, str | None, str | None, str, str, str, str]:
    """Return tariff rates + provenance: (mfn, eff, ag_name, ag_status, elig, data_status, source, retrieved_at)."""
    tariff = (
        db.query(TariffRate)
        .filter(
            TariffRate.exporter_iso2 == origin.upper(),
            TariffRate.importer_iso2 == dest.upper(),
            TariffRate.hs_code == hs_code,
            TariffRate.is_active.is_(True),
        )
        .order_by(TariffRate.version.desc())
        .first()
    )
    if not tariff:
        return (
            5.0,
            5.0,
            None,
            None,
            "mfn_fallback_estimate",
            "ESTIMATED_FALLBACK",
            "TRADEBRIDGE_DEFAULT_MFN_ESTIMATE",
            "2026-12-18",
        )

    agreement_name = None
    agreement_status = None
    if tariff.agreement_id:
        ag = db.query(TradeAgreement).filter(TradeAgreement.id == tariff.agreement_id).first()
        if ag:
            agreement_name = ag.name
            agreement_status = ag.status

    effective = tariff.mfn_duty_pct
    if (
        apply_preferential_fta
        and tariff.preferential_duty_pct is not None
        and agreement_status == "in_force"
    ):
        effective = tariff.preferential_duty_pct

    effective += tariff.anti_dumping_or_safeguard_pct
    return (
        tariff.mfn_duty_pct,
        round(effective, 2),
        agreement_name,
        agreement_status,
        tariff.eligibility_status,
        tariff.data_status,
        tariff.source,
        tariff.retrieved_at,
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


def calculate_landed_cost(db: Session, req: LandedCostRequest) -> LandedCostResponse:
    """Calculate landed cost across Incoterms 2020 without double-counting duty/VAT/CIF."""
    origin = req.origin_country.upper()
    dest = req.destination_country.upper()

    dest_country = db.query(Country).filter(Country.iso2 == dest).first()
    hs = db.query(HSCode).filter(HSCode.code == req.hs_code).first()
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
    if not dest_country:
        warnings.append(f"Destination {dest} not in reference catalog; using 15% default VAT.")
    vat_pct = dest_country.standard_vat_pct if dest_country else 15.0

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

    freight_rate = FREIGHT_USD_PER_KG_BY_DEST.get(dest, 0.45)
    intl_freight_total = (
        req.international_freight_total_usd
        if req.international_freight_total_usd is not None
        else round(max(350.0, total_weight_kg * freight_rate), 2)
    )

    fob_total = product_total + packaging_total + inland_total + docs_total
    cfr_total = fob_total + intl_freight_total
    insurance_total = round(cfr_total * (req.insurance_pct_of_cif / 100.0), 2)
    cif_total = cfr_total + insurance_total

    (
        mfn_pct,
        effective_duty_pct,
        ag_name,
        ag_status,
        _elig,
        tariff_status,
        tariff_source,
        tariff_retrieved,
    ) = resolve_effective_tariff_with_meta(
        db, origin, dest, req.hs_code, req.apply_preferential_fta
    )

    if req.apply_preferential_fta and ag_status == "signed_pending_ratification":
        warnings.append(
            f"{ag_name} is signed but awaiting ratification; MFN rate ({mfn_pct}%) applied instead of preferential rate."
        )
    elif req.apply_preferential_fta and ag_status == "in_force" and effective_duty_pct < mfn_pct:
        warnings.append(
            f"Preferential {effective_duty_pct}% rate applied under {ag_name}; valid Certificate of Origin is mandatory."
        )

    customs_duty_total = round(cif_total * (effective_duty_pct / 100.0), 2)

    cbam_total = 0.0
    eu_cbam_countries = {"DE", "FR", "IT", "ES", "NL", "BE"}
    if hs and hs.cbam_covered and dest in eu_cbam_countries:
        tonnes = total_weight_kg / 1000.0
        intensity = (
            req.verified_emissions_tco2_per_ton
            if req.verified_emissions_tco2_per_ton is not None
            else hs.cbam_default_intensity_tco2_per_ton
        )
        eur_to_usd = 1.08
        cbam_total = round(tonnes * intensity * req.cbam_carbon_price_eur_per_ton * eur_to_usd, 2)
        if req.verified_emissions_tco2_per_ton is None:
            warnings.append(
                f"EU CBAM default emissions ({hs.cbam_default_intensity_tco2_per_ton} tCO2e/t) used; verified MRV data can cut carbon cost."
            )

    dest_clearance_total = (
        req.destination_clearance_total_usd
        if req.destination_clearance_total_usd is not None
        else round(max(220.0, cif_total * 0.015), 2)
    )

    recoverable_vat_total = round((cif_total + customs_duty_total) * (vat_pct / 100.0), 2)

    economic_landed_total = round(
        cif_total
        + customs_duty_total
        + cbam_total
        + dest_clearance_total
        + (recoverable_vat_total if req.include_recoverable_vat else 0.0),
        2,
    )

    incoterm_quote_map = {
        "EXW": product_total + packaging_total,
        "FCA": product_total + packaging_total + round(inland_total * 0.6, 2) + docs_total,
        "FOB": fob_total,
        "CFR": cfr_total,
        "CIF": cif_total,
        "DAP": cif_total + dest_clearance_total,
        "DDP": cif_total + customs_duty_total + cbam_total + dest_clearance_total + recoverable_vat_total,
    }
    quoted_total = round(incoterm_quote_map[req.incoterm], 2)

    benchmark_buyer_unit = req.target_buyer_selling_price_usd
    if benchmark_buyer_unit is None:
        if obs and obs.quantity > 0:
            benchmark_buyer_unit = round((obs.trade_value_usd / obs.quantity) * 1.12, 2)
        else:
            benchmark_buyer_unit = round((economic_landed_total / req.quantity) * 1.24, 2)

    gross_spread_total = round((benchmark_buyer_unit * req.quantity) - economic_landed_total, 2)
    gross_spread_pct = (
        round((gross_spread_total / economic_landed_total) * 100.0, 2)
        if economic_landed_total > 0
        else 0.0
    )

    raw_items = [
        ("Ex-Works Manufacturing Cost", product_total, True, "Base factory cost"),
        ("Export Packaging", packaging_total, True, "Export-grade crating/palletizing"),
        (
            "Origin Inland Freight",
            inland_total,
            req.incoterm in {"FCA", "FOB", "CFR", "CIF", "DAP", "DDP"},
            "Factory to origin port/terminal",
        ),
        (
            "Export Clearance & Docs",
            docs_total,
            req.incoterm in {"FCA", "FOB", "CFR", "CIF", "DAP", "DDP"},
            "Customs filing, CoO, bill of lading",
        ),
        (
            "International Ocean/Air Freight",
            intl_freight_total,
            req.incoterm in {"CFR", "CIF", "DAP", "DDP"},
            f"Indicative lane benchmark ({origin}->{dest})",
        ),
        (
            "Marine Cargo Insurance",
            insurance_total,
            req.incoterm in {"CIF", "DAP", "DDP"},
            f"{req.insurance_pct_of_cif}% of CFR",
        ),
        (
            f"Import Customs Duty ({effective_duty_pct}%)",
            customs_duty_total,
            req.incoterm == "DDP",
            ag_name or "MFN tariff on CIF value",
        ),
        (
            "EU CBAM Carbon Cost",
            cbam_total,
            req.incoterm == "DDP",
            "2026+ CBAM certificate estimate" if cbam_total > 0 else "Not applicable for HS/market",
        ),
        (
            "Destination Port & Clearance",
            dest_clearance_total,
            req.incoterm in {"DAP", "DDP"},
            "Brokerage, THC, local drayage",
        ),
    ]

    line_items = [
        LandedCostLineItem(
            component=name,
            total_usd=round(amt, 2),
            per_unit_usd=round(amt / req.quantity, 2),
            included_in_incoterm_quote=included,
            note=note,
        )
        for name, amt, included, note in raw_items
    ]

    fx = USD_TO_DISPLAY_FX.get(req.display_currency, 1.0)
    return LandedCostResponse(
        origin_country=origin,
        destination_country=dest,
        hs_code=req.hs_code,
        incoterm=req.incoterm,
        perspective=req.perspective,
        display_currency=req.display_currency,
        fx_rate_usd_to_display=fx,
        quantity=req.quantity,
        quoted_price_total_usd=quoted_total,
        quoted_price_per_unit_usd=round(quoted_total / req.quantity, 2),
        total_landed_cost_usd=economic_landed_total,
        landed_cost_per_unit_usd=round(economic_landed_total / req.quantity, 2),
        recoverable_vat_total_usd=recoverable_vat_total,
        recoverable_vat_per_unit_usd=round(recoverable_vat_total / req.quantity, 2),
        cbam_total_usd=cbam_total,
        cbam_per_unit_usd=round(cbam_total / req.quantity, 2),
        applicable_duty_pct=effective_duty_pct,
        agreement_used=ag_name,
        tariff_data_status=tariff_status,
        tariff_source=tariff_source,
        tariff_retrieved_at=tariff_retrieved,
        benchmark_buyer_price_usd=round(benchmark_buyer_unit, 2),
        estimated_gross_spread_total_usd=gross_spread_total,
        estimated_gross_spread_pct=gross_spread_pct,
        line_items=line_items,
        warnings=warnings,
    )
