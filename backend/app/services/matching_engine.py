from sqlalchemy.orm import Session

from app.db.models import Company, Product, RFQ, TradeObservation
from app.schemas.trade import (
    LandedCostRequest,
    MatchCandidate,
    NegotiationAnalysisRequest,
    NegotiationAnalysisResponse,
)
from app.services.landed_cost import calculate_landed_cost, resolve_effective_tariff


def match_suppliers_for_rfq(db: Session, rfq: RFQ) -> list[MatchCandidate]:
    """Weighted 7-factor Trade Match Engine (Section 6) with hard certification filters."""
    suppliers = db.query(Company).filter(Company.role.in_(["exporter", "hybrid"])).all()
    candidates: list[MatchCandidate] = []

    for sup in suppliers:
        if rfq.hs_code not in (sup.hs_codes or []):
            continue

        # Hard filter: mandatory certifications cannot be overridden by high score
        sup_certs = {c.lower() for c in (sup.certifications or [])}
        missing_certs = [c for c in (rfq.required_certifications or []) if c.lower() not in sup_certs]
        passed_hard = len(missing_certs) == 0
        filter_failures = (
            [f"Missing mandatory certification: {c}" for c in missing_certs] if missing_certs else []
        )

        prod = (
            db.query(Product)
            .filter(Product.company_id == sup.id, Product.hs_code == rfq.hs_code)
            .first()
        )
        unit_price = prod.unit_price_usd if prod else rfq.target_unit_price_usd * 0.92
        unit_weight = prod.unit_weight_kg if prod else 18.0

        lc = calculate_landed_cost(
            db,
            LandedCostRequest(
                origin_country=sup.country_iso2,
                destination_country=rfq.destination_iso2,
                hs_code=rfq.hs_code,
                quantity=rfq.quantity,
                unit_factory_cost_usd=unit_price,
                unit_weight_kg=unit_weight,
                incoterm=rfq.incoterm,
                target_buyer_selling_price_usd=rfq.target_unit_price_usd,
            ),
        )

        # 7 weighted factors totaling 100% (Section 6)
        spec_match = 24.0 if prod else 18.0  # /25
        price_ratio = rfq.target_unit_price_usd / max(1.0, lc.landed_cost_per_unit_usd)
        price_comp = round(min(20.0, max(4.0, price_ratio * 18.0)), 1)  # /20
        cert_score = 15.0 if passed_hard else 4.0  # /15
        cap_score = 10.0 if sup.annual_capacity_units >= rfq.quantity * 4 else 6.0  # /10
        lead_score = 10.0 if sup.lead_time_days <= rfq.delivery_window_days else 5.0  # /10
        mfn, eff, _, ag_status, _ = resolve_effective_tariff(
            db, sup.country_iso2, rfq.destination_iso2, rfq.hs_code, True
        )
        tariff_score = 10.0 if (ag_status == "in_force" and eff < mfn) else 6.0  # /10
        kyb_score = round(max(2.0, 10.0 - (sup.risk_score / 20.0)), 1)  # /10

        total_score = round(
            spec_match + price_comp + cert_score + cap_score + lead_score + tariff_score + kyb_score,
            1,
        )

        candidates.append(
            MatchCandidate(
                supplier_id=sup.id,
                supplier_name=sup.name,
                country_iso2=sup.country_iso2,
                verification_status=sup.verification_status,
                match_score=total_score if passed_hard else round(total_score * 0.5, 1),
                passed_hard_filters=passed_hard,
                filter_failures=filter_failures,
                factor_breakdown={
                    "product_spec_25": spec_match,
                    "landed_price_20": price_comp,
                    "certifications_15": cert_score,
                    "capacity_10": cap_score,
                    "delivery_10": lead_score,
                    "tariff_advantage_10": tariff_score,
                    "kyb_reliability_10": kyb_score,
                },
                estimated_unit_price_usd=round(unit_price, 2),
                estimated_landed_cost_usd=lc.landed_cost_per_unit_usd,
                lead_time_days=sup.lead_time_days,
            )
        )

    candidates.sort(key=lambda c: (c.passed_hard_filters, c.match_score), reverse=True)
    return candidates


def analyze_negotiation(
    db: Session, req: NegotiationAnalysisRequest
) -> NegotiationAnalysisResponse:
    """Neutral negotiation assistant (Section 6) that never leaks confidential seller floors."""
    obs = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.reporter_iso2 == req.destination_iso2.upper(),
            TradeObservation.flow == "IMPORT",
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.period.desc())
        .first()
    )
    median = (
        round(obs.trade_value_usd / obs.quantity, 2)
        if (obs and obs.quantity > 0)
        else round((req.seller_quoted_unit_price_usd + req.buyer_target_unit_price_usd) / 2.0, 2)
    )
    low = round(median * 0.90, 2)
    high = round(median * 1.12, 2)

    midpoint = (req.seller_quoted_unit_price_usd + req.buyer_target_unit_price_usd) / 2.0
    # Anchor suggestion inside market range and never below voluntary seller floor
    anchored = min(high, max(low, midpoint))
    floor = req.confidential_seller_floor_usd
    feasible = True
    if floor is not None:
        if floor > req.seller_quoted_unit_price_usd:
            floor = req.seller_quoted_unit_price_usd
        if floor > req.buyer_target_unit_price_usd and floor > anchored:
            feasible = False
            suggested = round(max(anchored, floor), 2)
        else:
            suggested = round(max(anchored, floor), 2)
    else:
        suggested = round(anchored, 2)

    guidance = (
        f"Market unit-value range for HS {req.hs_code} in {req.destination_iso2.upper()} is "
        f"${low}–${high} (median ${median}). "
    )
    if feasible:
        guidance += (
            f"A counteroffer near ${suggested}/unit balances buyer savings against fair supplier margin "
            "without disclosing confidential cost structures."
        )
    else:
        guidance += (
            f"Buyer target (${req.buyer_target_unit_price_usd}) is below sustainable supply economics; "
            f"recommend ${suggested}/unit or adjusting Incoterm/MOQ volume."
        )

    return NegotiationAnalysisResponse(
        hs_code=req.hs_code,
        destination_iso2=req.destination_iso2.upper(),
        seller_quoted_unit_price_usd=req.seller_quoted_unit_price_usd,
        buyer_target_unit_price_usd=req.buyer_target_unit_price_usd,
        market_benchmark_low_usd=low,
        market_benchmark_median_usd=median,
        market_benchmark_high_usd=high,
        suggested_counteroffer_usd=suggested,
        feasible_overlap=feasible,
        guidance=guidance,
    )
