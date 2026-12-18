from sqlalchemy.orm import Session

from app.db.models import Country, HSCode, Product, RFQ, TradeObservation
from app.schemas.trade import (
    LandedCostRequest,
    MarketOpportunityResult,
    OpportunityScoreBreakdown,
    OpportunitySearchRequest,
    OpportunitySearchResponse,
    OpportunitySignal,
)
from app.services.landed_cost import calculate_landed_cost, resolve_effective_tariff


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, value)), 1)


def find_export_opportunities(
    db: Session, req: OpportunitySearchRequest
) -> OpportunitySearchResponse:
    """Rank global export markets using 3 explainable scores and all 10 hidden-opportunity detectors."""
    hs = db.query(HSCode).filter(HSCode.code == req.hs_code).first()
    hs_title = hs.title if hs else f"HS {req.hs_code}"

    unit_price = req.exporter_unit_price_usd
    unit_weight_kg = 18.0
    if unit_price is None:
        sample_prod = (
            db.query(Product)
            .filter(Product.hs_code == req.hs_code, Product.origin_iso2 == req.origin_country.upper())
            .first()
        )
        if sample_prod:
            unit_price = sample_prod.unit_price_usd
            unit_weight_kg = sample_prod.unit_weight_kg

    # Use latest period (2025) IMPORT observations
    obs_query = db.query(TradeObservation).filter(
        TradeObservation.hs_code == req.hs_code,
        TradeObservation.flow == "IMPORT",
        TradeObservation.period == "2025",
        TradeObservation.is_active.is_(True),
    )
    if req.target_markets:
        targets = [c.upper() for c in req.target_markets]
        obs_query = obs_query.filter(TradeObservation.reporter_iso2.in_(targets))

    observations = obs_query.all()
    max_import_val = max((o.trade_value_usd for o in observations), default=1.0)

    # Check competitor exporter stats for COMPETITOR_WEAKNESS detector
    competitor_exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.flow == "EXPORT",
            TradeObservation.period == "2025",
            TradeObservation.is_active.is_(True),
        )
        .all()
    )
    origin_exp = next((e for e in competitor_exports if e.reporter_iso2 == req.origin_country.upper()), None)
    origin_exp_unit = (
        (origin_exp.trade_value_usd / origin_exp.quantity)
        if (origin_exp and origin_exp.quantity > 0)
        else None
    )
    high_cost_or_slow_comp = [
        e for e in competitor_exports
        if e.reporter_iso2 != req.origin_country.upper()
        and (
            e.yoy_growth_pct < 5.0
            or (origin_exp_unit and e.quantity > 0 and (e.trade_value_usd / e.quantity) > origin_exp_unit * 1.15)
        )
    ]

    results: list[MarketOpportunityResult] = []
    for obs in observations:
        country = db.query(Country).filter(Country.iso2 == obs.reporter_iso2).first()
        if not country or country.iso2 == req.origin_country.upper():
            continue

        benchmark_unit = (
            round(obs.trade_value_usd / obs.quantity, 2) if obs.quantity > 0 else 150.0
        )
        baseline_factory_unit = unit_price if unit_price is not None else round(benchmark_unit * 0.72, 2)

        lc = calculate_landed_cost(
            db,
            LandedCostRequest(
                origin_country=req.origin_country,
                destination_country=country.iso2,
                hs_code=req.hs_code,
                quantity=req.quantity,
                unit_factory_cost_usd=baseline_factory_unit,
                unit_weight_kg=unit_weight_kg,
                incoterm="CIF",
                apply_preferential_fta=req.apply_preferential_fta,
                target_buyer_selling_price_usd=benchmark_unit,
                verified_emissions_tco2_per_ton=req.verified_cbam_intensity_tco2_per_ton,
                perspective=req.perspective,
            ),
        )

        mfn_pct, eff_duty_pct, ag_name, ag_status, _ = resolve_effective_tariff(
            db, req.origin_country, country.iso2, req.hs_code, req.apply_preferential_fta
        )

        # 1. Market Attractiveness S_m = f(D, G, P, C, R)
        demand_score = (obs.trade_value_usd / max_import_val) * 32.0
        growth_score = _clamp(obs.yoy_growth_pct * 1.4, 0, 26.0)
        price_gap_pct = (
            ((benchmark_unit - lc.landed_cost_per_unit_usd) / benchmark_unit) * 100.0
            if benchmark_unit > 0
            else 0.0
        )
        price_score = _clamp(12.0 + price_gap_pct * 0.55, 0, 24.0)
        concentration_score = _clamp(obs.supplier_concentration_hhi * 22.0, 4.0, 10.0)
        access_score = (country.ease_of_entry_score / 100.0) * 8.0
        market_attractiveness = _clamp(
            demand_score + growth_score + price_score + concentration_score + access_score
        )

        # 2. Trade Feasibility S_f = f(T, O, Q, L, V)
        tariff_adv_pts = max(0.0, mfn_pct - eff_duty_pct)
        tariff_score = _clamp(26.0 - eff_duty_pct * 1.2 + tariff_adv_pts * 1.5, 5.0, 32.0)
        origin_score = 22.0 if ag_status == "in_force" else (16.0 if ag_status == "signed_pending_ratification" else 14.0)
        cbam_penalty = min(15.0, (lc.cbam_per_unit_usd / max(1.0, benchmark_unit)) * 100.0)
        logistics_score = _clamp(
            25.0 - (lc.landed_cost_per_unit_usd - baseline_factory_unit) / max(1.0, baseline_factory_unit) * 35.0,
            8.0,
            25.0,
        )
        compliance_score = _clamp((country.ease_of_entry_score / 100.0) * 21.0 - cbam_penalty, 4.0, 21.0)
        trade_feasibility = _clamp(tariff_score + origin_score + logistics_score + compliance_score)

        # 3. Commercial Profitability
        unit_margin = round(benchmark_unit - lc.landed_cost_per_unit_usd, 2)
        total_profit = round(unit_margin * req.quantity, 2)
        margin_pct = (
            round((unit_margin / lc.landed_cost_per_unit_usd) * 100.0, 1)
            if lc.landed_cost_per_unit_usd > 0
            else 0.0
        )
        profitability_score = _clamp(42.0 + margin_pct * 1.6, 5.0, 99.0)

        overall_score = round(
            0.38 * market_attractiveness + 0.32 * trade_feasibility + 0.30 * profitability_score,
            1,
        )

        # All 10 Hidden Opportunity Detection Signals (Section 3)
        signals: list[OpportunitySignal] = []
        if obs.import_dependency_pct >= 75.0:
            signals.append(
                OpportunitySignal(
                    code="HIGH_IMPORT_DEPENDENCY",
                    label="High Import Dependency",
                    detail=f"{country.name} relies on imports for ~{obs.import_dependency_pct:.0f}% of supply.",
                    severity="positive",
                )
            )
        if price_gap_pct >= 10.0:
            signals.append(
                OpportunitySignal(
                    code="IMPORT_PRICE_GAP",
                    label="Import Price Gap",
                    detail=f"Benchmark (${benchmark_unit}) exceeds landed cost (${lc.landed_cost_per_unit_usd}) by {price_gap_pct:.1f}%.",
                    severity="positive",
                )
            )
        if obs.supplier_concentration_hhi >= 0.35:
            signals.append(
                OpportunitySignal(
                    code="SUPPLIER_CONCENTRATION",
                    label="Supplier Concentration",
                    detail=f"High HHI ({obs.supplier_concentration_hhi:.2f}) indicates concentrated supplier dependence.",
                    severity="positive",
                )
            )
        if obs.yoy_growth_pct >= 12.0:
            signals.append(
                OpportunitySignal(
                    code="DEMAND_ACCELERATION",
                    label="Demand Acceleration",
                    detail=f"Imports accelerating +{obs.yoy_growth_pct:.1f}% YoY.",
                    severity="positive",
                )
            )
        if ag_status == "in_force" and eff_duty_pct < mfn_pct:
            signals.append(
                OpportunitySignal(
                    code="TARIFF_ADVANTAGE",
                    label="Preferential FTA Advantage",
                    detail=f"{ag_name} cuts duty from {mfn_pct}% MFN to {eff_duty_pct}% with valid CoO.",
                    severity="positive",
                )
            )
        elif ag_status == "signed_pending_ratification":
            signals.append(
                OpportunitySignal(
                    code="FTA_PENDING_UPSIDE",
                    label="Pending FTA Upside",
                    detail=f"{ag_name} signed; MFN {mfn_pct}% applies until ratification.",
                    severity="caution",
                )
            )
        if high_cost_or_slow_comp:
            comp_names = ", ".join(c.reporter_iso2 for c in high_cost_or_slow_comp[:2])
            signals.append(
                OpportunitySignal(
                    code="COMPETITOR_WEAKNESS",
                    label="Competitor Weakness",
                    detail=f"Incumbent exporters ({comp_names}) show slower growth or higher unit export pricing vs {req.origin_country.upper()}.",
                    severity="positive",
                )
            )
        if country.is_reexport_hub:
            signals.append(
                OpportunitySignal(
                    code="RE_EXPORT_HUB_CAUTION",
                    label="Re-Export Hub Check",
                    detail=f"{country.name} acts as a regional re-export hub; verify final consumption destination.",
                    severity="caution",
                )
            )
        if obs.import_dependency_pct >= 65.0 and hs and hs.india_export_strength_score >= 80.0:
            signals.append(
                OpportunitySignal(
                    code="DOMESTIC_PRODUCTION_GAP",
                    label="Domestic Production Gap",
                    detail=f"{country.name} lacks local capacity ({obs.import_dependency_pct:.0f}% import reliance) while {req.origin_country.upper()} holds {hs.india_export_strength_score:.0f}/100 supply strength.",
                    severity="positive",
                )
            )
        if obs.seasonal_peak_quarter and obs.seasonal_peak_quarter != "Q1-Q4":
            signals.append(
                OpportunitySignal(
                    code="SEASONAL_DEMAND",
                    label=f"Peak {obs.seasonal_peak_quarter}",
                    detail=f"Predictable seasonal import surge in {obs.seasonal_peak_quarter}.",
                    severity="positive",
                )
            )
        if lc.cbam_per_unit_usd > 0:
            signals.append(
                OpportunitySignal(
                    code="CBAM_EXPOSURE",
                    label="EU CBAM Carbon Cost",
                    detail=f"Estimated ${lc.cbam_per_unit_usd}/unit CBAM cost; verified MRV emissions can reduce this.",
                    severity="risk",
                )
            )
        open_rfqs = (
            db.query(RFQ)
            .filter(RFQ.hs_code == req.hs_code, RFQ.destination_iso2 == country.iso2, RFQ.status == "open")
            .count()
        )
        if open_rfqs > 0:
            signals.append(
                OpportunitySignal(
                    code="BUYER_DEMAND_SIGNAL",
                    label="Active Opted-In RFQs",
                    detail=f"{open_rfqs} open verified buyer RFQ(s) for HS {req.hs_code} in {country.name}.",
                    severity="positive",
                )
            )

        rationale = (
            f"{country.name} imports ${obs.trade_value_usd / 1e6:,.1f}M/yr (+{obs.yoy_growth_pct:.1f}% YoY). "
            f"Estimated landed cost is ${lc.landed_cost_per_unit_usd}/unit vs ${benchmark_unit} market benchmark "
            f"({eff_duty_pct}% effective duty{f' under {ag_name}' if ag_name else ''})."
        )

        results.append(
            MarketOpportunityResult(
                country_iso2=country.iso2,
                country_name=country.name,
                region=country.region,
                import_value_usd=obs.trade_value_usd,
                yoy_growth_pct=obs.yoy_growth_pct,
                benchmark_unit_value_usd=benchmark_unit,
                mfn_duty_pct=mfn_pct,
                effective_duty_pct=eff_duty_pct,
                agreement_name=ag_name,
                agreement_status=ag_status,
                cbam_cost_per_unit_usd=lc.cbam_per_unit_usd,
                is_reexport_hub=country.is_reexport_hub,
                customs_disclosure_policy=country.customs_disclosure_policy,
                data_status=obs.data_status,
                source=obs.source,
                source_updated_at=obs.source_updated_at,
                classification_version=obs.classification_version,
                scores=OpportunityScoreBreakdown(
                    market_attractiveness=market_attractiveness,
                    trade_feasibility=trade_feasibility,
                    commercial_profitability_score=profitability_score,
                    overall_priority_score=overall_score,
                    estimated_landed_unit_cost_usd=lc.landed_cost_per_unit_usd,
                    benchmark_market_unit_value_usd=benchmark_unit,
                    estimated_unit_margin_usd=unit_margin,
                    estimated_total_profit_usd=total_profit,
                    margin_pct=margin_pct,
                    confidence="medium" if obs.data_status == "SEEDED_ILLUSTRATIVE" else "high",
                ),
                signals=signals,
                rationale=rationale,
            )
        )

    results.sort(key=lambda r: r.scores.overall_priority_score, reverse=True)
    return OpportunitySearchResponse(
        hs_code=req.hs_code,
        hs_title=hs_title,
        origin_country=req.origin_country.upper(),
        quantity=req.quantity,
        results=results,
        data_disclaimer=(
            "Illustrative MVP benchmark dataset aligned to HS2022 and 2026 FTA regimes. "
            "Unit values are aggregated customs benchmarks, not binding buyer quotes."
        ),
    )
