import math
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import BilateralTradeFlow, Company, Country, HSCode, Product, RFQ, TradeObservation
from app.services.restrictions import get_restriction
from app.schemas.trade import (
    RestrictionNotice,
    IncotermType,
    LandedCostRequest,
    MarketOpportunityResult,
    OpportunityScoreBreakdown,
    OpportunitySearchRequest,
    OpportunitySearchResponse,
    OpportunitySignal,
    OpportunityVerdict,
    ScoringWeights,
)
from app.services.external_data import format_source_label
from app.services.landed_cost import calculate_landed_cost, resolve_effective_tariff


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, value)), 1)


MIN_MARKET_IMPORT_USD = 250_000.0
OUTLIER_FACTOR = 4.0
# An HS6 line mixes many products; if the market's average customs unit value is more than this multiple of
# the seller's own unit cost the two are almost certainly not the same product (size/grade mix), not an arbitrage.
PRICE_COMPARABILITY_MAX = 3.0


def _raw_unit_value(o: TradeObservation) -> tuple[str, float] | None:
    if o.quantity > 0:
        return "qty", o.trade_value_usd / o.quantity
    if o.net_weight_kg > 0:
        return "kg", o.trade_value_usd / o.net_weight_kg
    return None


_BACI_FLAG: dict[str, tuple[float, bool]] = {}


def _baci_loaded_for(db: Session, period: str) -> bool:
    """Whether CEPII BACI bilateral rows exist for the period. Scanning 8M rows per request is far too slow,
    so the answer is remembered for 10 minutes (it only changes when an ingestion run finishes)."""
    import time as _t

    hit = _BACI_FLAG.get(period)
    if hit and _t.time() - hit[0] < 600:
        return hit[1]
    found = (
        db.query(BilateralTradeFlow.id)
        .filter(BilateralTradeFlow.source_id == "CEPII_BACI", BilateralTradeFlow.period == period)
        .first()
        is not None
    )
    _BACI_FLAG[period] = (_t.time(), found)
    return found


def find_export_opportunities(
    db: Session, req: OpportunitySearchRequest
) -> OpportunitySearchResponse:
    """Rank global export markets with customizable factor weights, volume rankings, and Opportunity Verdicts."""
    origin_u = req.origin_country.upper()
    hs = db.query(HSCode).filter(HSCode.code == req.hs_code).first()
    hs_title = hs.title if hs else f"HS {req.hs_code}"

    unit_price = req.exporter_unit_price_usd
    unit_weight_kg: float | None = None  # only set from a real product record; never assumed
    if unit_price is None:
        prod = (
            db.query(Product)
            .filter(Product.hs_code == req.hs_code, Product.origin_iso2 == origin_u)
            .first()
        )
        if prod:
            unit_price = prod.unit_price_usd
            unit_weight_kg = prod.unit_weight_kg or None

    latest_period = (
        db.query(func.max(TradeObservation.period))
        .filter(
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.flow == "IMPORT",
            TradeObservation.is_active.is_(True),
        )
        .scalar()
    )
    if not latest_period:
        return OpportunitySearchResponse(
            hs_code=req.hs_code,
            hs_title=hs_title,
            origin_country=origin_u,
            quantity=req.quantity,
            items=[],
            page=req.page,
            pageSize=req.pageSize,
            total=0,
            totalPages=1,
            summary={
                "period": None,
                "total_import_pool_usd": 0.0,
                "total_import_quantity": 0.0,
                "active_fta_count": 0,
                "pending_fta_count": 0,
                "best_margin_pct": 0.0,
                "top_country": None,
                "top_country_flag": None,
                "top_score": 0.0,
            },
        )

    obs_query = db.query(TradeObservation).filter(
        TradeObservation.hs_code == req.hs_code,
        TradeObservation.flow == "IMPORT",
        TradeObservation.period == latest_period,
        TradeObservation.is_active.is_(True),
    )
    if not req.target_markets:
        # Tiny markets produce unstable unit values; an explicit target list bypasses this floor.
        obs_query = obs_query.filter(TradeObservation.trade_value_usd >= req.min_market_import_usd)
    if req.target_markets:
        targets = [c.upper() for c in req.target_markets]
        obs_query = obs_query.filter(TradeObservation.reporter_iso2.in_(targets))

    observations = obs_query.all()

    origin_restriction = get_restriction(origin_u)
    bilateral = {
        b.reporter_iso2: b
        for b in db.query(BilateralTradeFlow).filter(
            BilateralTradeFlow.partner_iso2 == origin_u,
            BilateralTradeFlow.hs_code == req.hs_code,
            BilateralTradeFlow.period == latest_period,
            BilateralTradeFlow.is_active.is_(True),
        )
    }
    excluded_restricted: list[str] = []
    baci_loaded = _baci_loaded_for(db, latest_period)
    max_import_val = max((o.trade_value_usd for o in observations), default=1.0)
    max_import_qty = max(
        ((o.quantity if o.quantity > 0 else o.net_weight_kg) for o in observations),
        default=1.0,
    ) or 1.0

    # Value & Volume ranks across all observations for this HS code & period
    by_val_order = sorted(observations, key=lambda o: o.trade_value_usd, reverse=True)
    by_qty_order = sorted(
        observations,
        key=lambda o: (o.quantity if o.quantity > 0 else o.net_weight_kg),
        reverse=True,
    )
    val_rank_map = {o.reporter_iso2: idx + 1 for idx, o in enumerate(by_val_order)}
    qty_rank_map = {o.reporter_iso2: idx + 1 for idx, o in enumerate(by_qty_order)}

    # Historical periods for sparklines
    all_hist = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.flow == "IMPORT",
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.period.asc())
        .all()
    )
    hist_by_country: dict[str, list[float]] = {}
    for h in all_hist:
        hist_by_country.setdefault(h.reporter_iso2, []).append(round(h.trade_value_usd / 1e6, 2))

    # Competitor exporter stats
    competitor_exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == req.hs_code,
            TradeObservation.flow == "EXPORT",
            TradeObservation.period == latest_period,
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .all()
    )
    tot_global_exp = sum(e.trade_value_usd for e in competitor_exports) or 1.0
    country_lookup = {c.iso2: c for c in db.query(Country).all()}
    top_competitors_list = [
        {
            "iso2": e.reporter_iso2,
            "name": country_lookup[e.reporter_iso2].name if e.reporter_iso2 in country_lookup else e.reporter_iso2,
            "flag": country_lookup[e.reporter_iso2].flag_emoji if e.reporter_iso2 in country_lookup else "",
            "share_pct": round((e.trade_value_usd / tot_global_exp) * 100.0, 1),
            "yoy_pct": round(e.yoy_growth_pct, 1),
        }
        for e in competitor_exports[:4]
        if e.reporter_iso2 != origin_u
    ]

    origin_exp = next((e for e in competitor_exports if e.reporter_iso2 == origin_u), None)
    origin_exp_unit = (
        (origin_exp.trade_value_usd / origin_exp.quantity)
        if (origin_exp and origin_exp.quantity > 0)
        else None
    )
    origin_exp_per_kg = (
        origin_exp.trade_value_usd / origin_exp.net_weight_kg if (origin_exp and origin_exp.net_weight_kg > 0) else None
    )
    # Cost basis, strictly sourced: user input, else origin's own Comtrade export unit value, else unknown.
    if unit_price is not None:
        cost_basis, cost_unit = "user_input", unit_price
    elif origin_exp_unit or origin_exp_per_kg:
        cost_basis, cost_unit = "comtrade_origin_export_unit_value", round(origin_exp_unit or origin_exp_per_kg, 2)
    else:
        cost_basis, cost_unit = "missing", 0.0
    cost_warning = {
        "user_input": None,
        "comtrade_origin_export_unit_value": (
            f"No product cost entered. Margins use {origin_u}'s average export unit value from UN Comtrade "
            f"(${cost_unit}/{'unit' if origin_exp_unit else 'kg'}) as a market proxy. Enter your own cost for an accurate margin."
        ),
        "missing": (
            "No product cost entered and no origin export unit value exists in the data, so margins are not "
            "calculated. Enter your unit cost to see profitability."
        ),
    }[cost_basis]
    high_cost_or_slow_comp = [
        e
        for e in competitor_exports
        if e.reporter_iso2 != origin_u
        and (
            e.yoy_growth_pct < 5.0
            or (origin_exp_unit and e.quantity > 0 and (e.trade_value_usd / e.quantity) > origin_exp_unit * 1.15)
        )
    ]

    # Resolve normalized weight configuration
    weights = req.weights or (
        ScoringWeights(demand=14, growth=10, volume=28, price=10, tariff=12, competition=12, logistics=8, risk=6)
        if req.volume_focus
        else ScoringWeights()
    )
    weight_sum = (
        weights.demand
        + weights.growth
        + weights.volume
        + weights.price
        + weights.tariff
        + weights.competition
        + weights.logistics
        + weights.risk
    ) or 1.0

    import statistics

    uv_by_basis: dict[str, list[float]] = {}
    for o in observations:
        r = _raw_unit_value(o)
        if r:
            uv_by_basis.setdefault(r[0], []).append(r[1])
    uv_median = {b: statistics.median(v) for b, v in uv_by_basis.items() if v}

    all_companies = db.query(Company).all()
    all_results: list[MarketOpportunityResult] = []
    price_bases: set[str] = set()
    margin_rows = 0
    search_term = req.search.strip().lower()

    for obs in observations:
        country = country_lookup.get(obs.reporter_iso2)
        if not country or country.iso2 == origin_u:
            continue
        if search_term and search_term not in country.name.lower() and search_term not in country.iso2.lower():
            continue

        obs_qty = obs.quantity if obs.quantity > 0 else obs.net_weight_kg
        # Unit value: per unit when units were reported, else per kg (converted via a real product weight if known).
        if obs.quantity > 0:
            per_kg_row = False
            benchmark_unit = round(obs.trade_value_usd / obs.quantity, 2)
            row_weight = unit_weight_kg or (obs.net_weight_kg / obs.quantity if obs.net_weight_kg > 0 else None)
        elif obs.net_weight_kg > 0:
            per_kg_row = True
            row_weight = unit_weight_kg or 1.0
            benchmark_unit = round(obs.trade_value_usd / obs.net_weight_kg * row_weight, 2)
        else:
            continue  # no quantity or weight reported, so no real unit value; never invent one
        price_bases.add("per_kg" if (per_kg_row and unit_weight_kg is None) else "per_unit")

        row_missing = cost_basis == "missing"
        raw = _raw_unit_value(obs)
        med = uv_median.get(raw[0]) if raw else None
        unit_outlier = bool(raw and med and (raw[1] > req.price_outlier_factor * med or raw[1] < med / req.price_outlier_factor))
        if unit_outlier:
            row_missing = True  # reported unit value is far from the global median: likely a different product mix
        row_cost = cost_unit
        if cost_basis == "user_input" and per_kg_row and unit_weight_kg is None:
            row_missing = True  # a per-unit cost can't be compared with a per-kg price without a unit weight
        elif cost_basis == "comtrade_origin_export_unit_value":
            if per_kg_row and origin_exp_per_kg:
                row_cost = round(origin_exp_per_kg * row_weight, 2)
            elif not per_kg_row and origin_exp_unit:
                row_cost = round(origin_exp_unit, 2)
            else:
                row_missing = True
        price_incomparable = bool(
            not row_missing and row_cost and row_cost > 0 and benchmark_unit > PRICE_COMPARABILITY_MAX * row_cost
        )
        if price_incomparable:
            row_missing = True
        baseline_factory_unit = benchmark_unit if row_missing else row_cost  # missing: customs-value proxy only

        lc = calculate_landed_cost(
            db,
            LandedCostRequest(
                origin_country=origin_u,
                destination_country=country.iso2,
                hs_code=req.hs_code,
                quantity=req.quantity,
                unit_factory_cost_usd=baseline_factory_unit,
                unit_weight_kg=row_weight or 1.0,
                incoterm="CIF",
                apply_preferential_fta=req.apply_preferential_fta,
                target_buyer_selling_price_usd=benchmark_unit,
                verified_emissions_tco2_per_ton=req.verified_cbam_intensity_tco2_per_ton,
                perspective=req.perspective,
            ),
        )

        mfn_pct, eff_duty_pct, ag_name, ag_status, _ = resolve_effective_tariff(
            db, origin_u, country.iso2, req.hs_code, req.apply_preferential_fta
        )
        if req.fta_only and ag_status != "in_force":
            continue

        dest_restriction = get_restriction(country.iso2)
        if dest_restriction and dest_restriction.level == "embargo" and not req.include_restricted:
            excluded_restricted.append(country.iso2)
            continue
        bil = bilateral.get(country.iso2)
        origin_value = bil.trade_value_usd if bil else None
        origin_share = (
            round(bil.trade_value_usd / obs.trade_value_usd * 100.0, 2) if bil and obs.trade_value_usd > 0 else None
        )
        origin_status = (
            ("no_reported_trade" if baci_loaded else "not_available")
            if not bil
            else ("reported" if bil.has_trade else "no_reported_trade")
        )
        if not bil and baci_loaded:
            origin_value, origin_share = 0.0, 0.0

        # 8 Normalized Factor Scores (0-100 each)
        f_demand = _clamp((obs.trade_value_usd / max_import_val) * 100.0, 10.0, 100.0)
        f_growth = _clamp(50.0 + obs.yoy_growth_pct * 2.2, 5.0, 100.0)
        f_volume = _clamp((obs_qty / max_import_qty) * 100.0, 8.0, 100.0)
        price_gap_pct = (
            ((benchmark_unit - lc.landed_cost_per_unit_usd) / benchmark_unit) * 100.0
            if benchmark_unit > 0
            else 0.0
        )
        f_price = _clamp(50.0 + price_gap_pct * 1.4, 5.0, 100.0)
        tariff_adv_pts = max(0.0, mfn_pct - eff_duty_pct)
        f_tariff = _clamp(88.0 - eff_duty_pct * 4.2 + tariff_adv_pts * 3.5 + (10.0 if ag_status == "in_force" else 0.0), 10.0, 100.0)
        f_competition = _clamp(35.0 + obs.supplier_concentration_hhi * 120.0 + (12.0 if high_cost_or_slow_comp else 0.0), 15.0, 98.0)
        logistics_ratio = (lc.landed_cost_per_unit_usd - baseline_factory_unit) / max(1.0, baseline_factory_unit)
        f_logistics = _clamp(95.0 - logistics_ratio * 90.0 - (12.0 if lc.cbam_per_unit_usd > 0 else 0.0), 15.0, 98.0)
        f_risk = _clamp(country.ease_of_entry_score - (8.0 if country.is_reexport_hub else 0.0), 20.0, 98.0)

        market_attractiveness = _clamp(0.40 * f_demand + 0.30 * f_growth + 0.30 * f_volume)
        trade_feasibility = _clamp(0.45 * f_tariff + 0.30 * f_logistics + 0.25 * f_risk)
        if row_missing:
            price_gap_pct = 0.0
            f_price = 50.0
        margin_rows += 0 if row_missing else 1
        unit_margin = 0.0 if row_missing else round(benchmark_unit - lc.landed_cost_per_unit_usd, 2)
        total_profit = round(unit_margin * req.quantity, 2)
        margin_pct = (
            round((unit_margin / lc.landed_cost_per_unit_usd) * 100.0, 1)
            if lc.landed_cost_per_unit_usd > 0 and not row_missing
            else 0.0
        )
        profitability_score = _clamp(0.65 * f_price + 0.35 * _clamp(45.0 + margin_pct * 1.5), 5.0, 99.0)

        access_bonus = min(8.0, (origin_share or 0.0) * 0.8)  # demonstrated supply into this market
        overall_score = round(
            min(100.0, access_bonus + (
                weights.demand * f_demand
                + weights.growth * f_growth
                + weights.volume * f_volume
                + weights.price * f_price
                + weights.tariff * f_tariff
                + weights.competition * f_competition
                + weights.logistics * f_logistics
                + weights.risk * f_risk
            )
            / weight_sum),
            1,
        )

        # Hidden opportunity signals
        signals: list[OpportunitySignal] = []
        if origin_status == "reported" and origin_share is not None:
            signals.append(
                OpportunitySignal(
                    code="ESTABLISHED_SUPPLIER" if origin_share >= 5.0 else "FOOTHOLD",
                    label="Established supplier" if origin_share >= 5.0 else "Existing foothold",
                    detail=f"{origin_u} already supplied ${origin_value / 1e6:.2f}M ({origin_share:.1f}% of {country.name}'s imports) in {latest_period}.",
                    severity="positive",
                )
            )
        elif origin_status == "no_reported_trade":
            signals.append(
                OpportunitySignal(
                    code="UNTAPPED_MARKET",
                    label="Untapped market",
                    detail=f"No meaningful {origin_u} exports of this product to {country.name} in {latest_period} (under $100k reported), so you would be a new entrant.",
                    severity="caution",
                )
            )
        if price_incomparable:
            signals.append(
                OpportunitySignal(
                    code="PRICE_NOT_COMPARABLE",
                    label="Prices not like-for-like",
                    detail=f"{country.name}'s average import unit value (${benchmark_unit:,.2f}) is over {PRICE_COMPARABILITY_MAX:.0f}x your unit cost (${row_cost:,.2f}). HS {req.hs_code} mixes products of different size/grade, so the margin is hidden. Compare against a quote or price list for your exact product.",
                    severity="caution",
                )
            )
        if unit_outlier:
            signals.append(
                OpportunitySignal(
                    code="UNIT_VALUE_OUTLIER",
                    label="Unit value outlier",
                    detail=f"{country.name}'s reported unit value (${raw[1]:,.2f}/{raw[0]}) is more than {req.price_outlier_factor:.0f}x away from the global median (${med:,.2f}). Margin hidden; check product comparability.",
                    severity="caution",
                )
            )
        if dest_restriction:
            signals.append(
                OpportunitySignal(
                    code="TRADE_RESTRICTION",
                    label=f"{dest_restriction.level.title()} restrictions",
                    detail=dest_restriction.summary,
                    severity="risk",
                )
            )
        vol_rank = qty_rank_map.get(country.iso2, 99)
        val_rank = val_rank_map.get(country.iso2, 99)
        high_vol_low_comp = vol_rank <= max(4, math.ceil(len(observations) * 0.4)) and (
            obs.supplier_concentration_hhi >= 0.24 or f_competition >= 65.0
        )
        if high_vol_low_comp:
            signals.append(
                OpportunitySignal(
                    code="HIGH_VOL_LOW_COMPETITION",
                    label="High-Volume Low-Competition",
                    detail=f"Ranks #{vol_rank} by physical quantity with room to win share (competition index {f_competition:.0f}/100).",
                    severity="positive",
                )
            )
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
        if obs.yoy_growth_pct >= 10.0:
            signals.append(
                OpportunitySignal(
                    code="DEMAND_ACCELERATION",
                    label="Demand Acceleration",
                    detail=f"Imports growing +{obs.yoy_growth_pct:.1f}% YoY.",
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
        if country.is_reexport_hub:
            signals.append(
                OpportunitySignal(
                    code="RE_EXPORT_HUB_CAUTION",
                    label="Re-Export Hub Check",
                    detail=f"{country.name} acts as a regional re-export hub; verify final consumption destination.",
                    severity="caution",
                )
            )
        if lc.cbam_per_unit_usd > 0:
            signals.append(
                OpportunitySignal(
                    code="CBAM_EXPOSURE",
                    label="EU CBAM Carbon Cost",
                    detail=f"Estimated ${lc.cbam_per_unit_usd}/unit CBAM cost; verified MRV emissions reduce this.",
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

        # Opportunity Verdict & Sell-to-Country Step-by-Step Guide
        verdict_label = (
            "Strong"
            if (overall_score >= 66.0 and margin_pct >= 0.0)
            else ("Watch" if overall_score >= 48.0 else "Avoid")
        )
        reasons = [
            f"Import volume: ${obs.trade_value_usd / 1e6:,.1f}M ({obs_qty:,.0f} {obs.quantity_unit}, #{vol_rank} by quantity)",
            f"Net landed margin modeled at {margin_pct:+.1f}% under {eff_duty_pct}% effective duty ({ag_name or 'MFN'}).",
        ]
        if ag_status == "in_force":
            reasons.append(f"Preferential tariff in force under {ag_name} — cuts duty from {mfn_pct}% MFN.")
        if lc.cbam_per_unit_usd > 0:
            reasons.append(f"Subject to EU CBAM (${lc.cbam_per_unit_usd}/unit default); MRV declaration recommended.")

        best_incoterm: IncotermType = "DDP" if ag_status == "in_force" and country.ease_of_entry_score >= 82 else ("CIF" if obs.trade_value_usd >= 50_000_000 else "FOB")
        req_docs = ["Commercial Invoice", "Packing List", "Bill of Lading / Air Waybill"]
        if ag_status == "in_force":
            req_docs.append(f"Electronic Certificate of Origin ({ag_name})")
        if lc.cbam_per_unit_usd > 0:
            req_docs.append("EU CBAM Quarterly Emissions Report (MRV)")
        if country.iso2 == "US":
            req_docs.extend(["ISF 10+2 Pre-Arrival Filing", "UL / FCC Declaration"])
        elif country.iso2 in {"DE", "FR", "NL", "IT"}:
            req_docs.extend(["CE Technical File", "EORI Registration"])
        elif country.iso2 == "GB":
            req_docs.extend(["UKCA Compliance Mark", "UK EORI Number"])

        dest_companies = [c.name for c in all_companies if c.country_iso2 == country.iso2]
        buyer_segments = dest_companies if dest_companies else [
            f"{country.name} Industrial Distributors",
            f"OEM Component Buyers ({country.region})",
        ]

        verdict_obj = OpportunityVerdict(
            verdict=verdict_label,
            headline=f"{verdict_label} entry path for HS {req.hs_code} from {origin_u} to {country.name}",
            reasons=reasons,
            best_incoterm=best_incoterm,
            required_documents=req_docs,
            top_competitors=top_competitors_list,
            buyer_segments=buyer_segments,
            step_by_step_guide=[
                f"1. Confirm HS {req.hs_code} buyer specification & certifications ({', '.join(req_docs[3:5]) or 'ISO 9001'}).",
                f"2. Quote {best_incoterm} pricing targeting ${benchmark_unit}/unit benchmark (${lc.landed_cost_per_unit_usd}/unit landed cost).",
                f"3. Secure {req_docs[3] if len(req_docs) > 3 else 'Origin & Customs Docs'} prior to container stuffing at {origin_u} port.",
                f"4. Engage verified buyers / open RFQs in {country.name} under Irrevocable L/C or ECGC cover.",
            ],
        )

        rationale = (
            f"{country.name} imported ${obs.trade_value_usd / 1e6:,.1f}M ({obs_qty:,.0f} {obs.quantity_unit}) in {latest_period} "
            f"({obs.yoy_growth_pct:+.1f}% YoY). Estimated landed cost is ${lc.landed_cost_per_unit_usd}/unit "
            f"vs ${benchmark_unit} market benchmark ({eff_duty_pct}% effective duty{f' under {ag_name}' if ag_name else ''})."
        )

        all_results.append(
            MarketOpportunityResult(
                country_iso2=country.iso2,
                country_iso3=country.iso3,
                country_name=country.name,
                flag_emoji=country.flag_emoji,
                region=country.region,
                import_value_usd=obs.trade_value_usd,
                import_quantity=obs_qty,
                net_weight_kg=obs.net_weight_kg,
                quantity_unit=obs.quantity_unit,
                volume_rank=vol_rank,
                value_rank=val_rank,
                high_volume_low_competition=high_vol_low_comp,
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
                source_label=format_source_label(db, obs.source_id or obs.source, obs.data_status, obs.source_updated_at),
                source_updated_at=obs.source_updated_at,
                classification_version=obs.classification_version,
                origin_import_value_usd=origin_value,
                origin_share_pct=origin_share,
                origin_trade_status=origin_status,
                restriction=RestrictionNotice(**dest_restriction.model_dump()) if dest_restriction else None,
                sparkline=hist_by_country.get(country.iso2, [round(obs.trade_value_usd / 1e6, 2)]),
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
                    confidence="high" if obs.data_status == "LIVE_INGESTED_OFFICIAL" else "medium",
                    factor_scores={
                        "demand": f_demand,
                        "growth": f_growth,
                        "volume": f_volume,
                        "unit_price": f_price,
                        "tariff_fta": f_tariff,
                        "competition": f_competition,
                        "logistics": f_logistics,
                        "risk": f_risk,
                    },
                ),
                signals=signals,
                verdict=verdict_obj,
                rationale=rationale,
            )
        )

    def sort_val(item: MarketOpportunityResult) -> float:
        mapping = {
            "import_value_usd": item.import_value_usd,
            "import_quantity": item.import_quantity,
            "yoy_growth_pct": item.yoy_growth_pct,
            "effective_duty_pct": item.effective_duty_pct,
            "estimated_landed_unit_cost_usd": item.scores.estimated_landed_unit_cost_usd,
            "margin_pct": item.scores.margin_pct,
            "overall_priority_score": item.scores.overall_priority_score,
        }
        return mapping.get(req.sort_by, item.scores.overall_priority_score)

    is_desc = req.sort_dir == "desc"
    all_results.sort(
        key=lambda item: (-sort_val(item) if is_desc else sort_val(item), item.country_iso2)
    )

    total = len(all_results)
    total_pages = max(1, math.ceil(total / req.pageSize))
    safe_page = min(req.page, total_pages)
    start = (safe_page - 1) * req.pageSize
    paged_items = all_results[start : start + req.pageSize]

    summary = {
        "period": latest_period,
        "total_import_pool_usd": sum(r.import_value_usd for r in all_results),
        "total_import_quantity": sum(r.import_quantity for r in all_results),
        "active_fta_count": sum(1 for r in all_results if r.agreement_status == "in_force"),
        "pending_fta_count": sum(1 for r in all_results if r.agreement_status == "signed_pending_ratification"),
        "high_vol_low_comp_count": sum(1 for r in all_results if r.high_volume_low_competition),
        "best_margin_pct": (
            None if margin_rows == 0 else max((r.scores.margin_pct for r in all_results), default=0.0)
        ),
        "price_basis": "per_kg" if price_bases == {"per_kg"} else ("mixed" if len(price_bases) > 1 else "per_unit"),
        "min_market_import_usd": req.min_market_import_usd,
        "price_outlier_factor": req.price_outlier_factor,
        "excluded_restricted_countries": sorted(set(excluded_restricted)),
        "origin_restriction": origin_restriction.model_dump() if origin_restriction else None,
        "origin_data_coverage": f"{len(bilateral)} of {len(observations)} markets have origin-specific trade data",
        "cost_basis": cost_basis,
        "cost_unit_usd": cost_unit if cost_basis != "missing" else None,
        "cost_warning": cost_warning,
        "benchmark_note": (
            f"Benchmarks are the average import unit value for all of HS {req.hs_code}, which mixes "
            "products of different specification and size. Check comparability before relying on a margin."
            + (" Prices are shown per kg because most markets report weight, not units. Add your product's unit weight to compare per unit."
               if price_bases == {"per_kg"} else "")
        ),
        "top_country": all_results[0].country_name if all_results else None,
        "top_country_flag": all_results[0].flag_emoji if all_results else None,
        "top_country_iso2": all_results[0].country_iso2 if all_results else None,
        "top_score": all_results[0].scores.overall_priority_score if all_results else 0.0,
    }

    return OpportunitySearchResponse(
        hs_code=req.hs_code,
        hs_title=hs_title,
        origin_country=origin_u,
        quantity=req.quantity,
        items=paged_items,
        page=safe_page,
        pageSize=req.pageSize,
        total=total,
        totalPages=total_pages,
        summary=summary,
    )
