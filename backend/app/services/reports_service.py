from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import (
    Country,
    HSCode,
    MarketplaceListing,
    Quotation,
    RFQ,
    TradeObservation,
    TradeOrder,
)
from app.schemas.trade import LandedCostRequest, OpportunitySearchRequest
from app.services.external_data import get_fx_multiplier
from app.services.landed_cost import calculate_landed_cost
from app.services.opportunity_engine import find_export_opportunities


def build_report(
    db: Session,
    report_type: str,
    hs_code: str,
    origin: str,
    from_year: str,
    to_year: str,
    currency: str,
    destination: str = "",
) -> dict:
    """Return structured, currency-converted report datasets for all report sub-tabs and charts."""
    fx = get_fx_multiplier(db, currency)
    cur = currency.upper()
    origin_u = origin.upper()
    dest_u = destination.upper() if destination else ""
    country_map = {c.iso2: c for c in db.query(Country).all()}
    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()

    opp = find_export_opportunities(
        db,
        OpportunitySearchRequest(
            origin_country=origin_u,
            hs_code=hs_code,
            target_markets=[dest_u] if dest_u else None,
            quantity=1000,
            page=1,
            pageSize=200,
        ),
    )

    imp_query = db.query(TradeObservation).filter(
        TradeObservation.hs_code == hs_code,
        TradeObservation.flow == "IMPORT",
        TradeObservation.is_active.is_(True),
        TradeObservation.period >= from_year,
        TradeObservation.period <= to_year,
    )
    if dest_u:
        imp_query = imp_query.filter(TradeObservation.reporter_iso2 == dest_u)
    imports_hist = imp_query.order_by(TradeObservation.period.asc()).all()

    by_period: dict[str, list[TradeObservation]] = {}
    for row in imports_hist:
        by_period.setdefault(row.period, []).append(row)

    demand_trend_line = []
    import_pool_area = []
    for per in sorted(by_period.keys()):
        rows = by_period[per]
        tot_val = sum(r.trade_value_usd for r in rows) * fx
        tot_qty = sum(r.quantity if r.quantity > 0 else r.net_weight_kg for r in rows)
        avg_uv = round((tot_val / tot_qty), 2) if tot_qty > 0 else 0.0
        demand_trend_line.append(
            {
                "period": per,
                "import_value": round(tot_val, 2),
                "avg_unit_value": avg_uv,
            }
        )
        by_reg: dict[str, float] = {}
        for r in rows:
            reg = country_map[r.reporter_iso2].region if r.reporter_iso2 in country_map else "Other"
            by_reg[reg] = by_reg.get(reg, 0.0) + r.trade_value_usd * fx
        import_pool_area.append({"period": per, "regions": {k: round(v, 2) for k, v in by_reg.items()}})

    top_destination_bar = [
        {
            "iso2": m.country_iso2,
            "country": m.country_name,
            "flag": m.flag_emoji,
            "import_value": round(m.import_value_usd * fx, 2),
            "import_quantity": round(m.import_quantity, 1),
            "score": m.scores.overall_priority_score,
        }
        for m in opp.items[:12]
    ]

    # Heatmap 1: YoY growth by country x period
    heatmap_periods = sorted(by_period.keys())
    heatmap_countries = sorted({r.reporter_iso2 for r in imports_hist})[:12]
    obs_lookup = {(r.reporter_iso2, r.period): r.yoy_growth_pct for r in imports_hist}
    yoy_heatmap = []
    for iso in heatmap_countries:
        c_name = country_map[iso].name if iso in country_map else iso
        for per in heatmap_periods:
            if (iso, per) in obs_lookup:
                yoy_heatmap.append(
                    {"country": c_name, "iso2": iso, "period": per, "yoy_pct": round(obs_lookup[(iso, per)], 1)}
                )

    # Heatmap 2: YoY growth by region x period
    reg_per_vals: dict[tuple[str, str], list[float]] = {}
    for r in imports_hist:
        reg = country_map[r.reporter_iso2].region if r.reporter_iso2 in country_map else "Other"
        reg_per_vals.setdefault((reg, r.period), []).append(r.yoy_growth_pct)
    yoy_region_heatmap = [
        {"region": reg, "period": per, "yoy_pct": round(sum(vals) / len(vals), 1)}
        for (reg, per), vals in sorted(reg_per_vals.items())
    ]

    # Heatmap 3: Product x Country demand matrix across top active HS codes
    # Newest period for this product via the (hs, flow, period) index; a table-wide MAX() scans millions of rows.
    latest_per_global = (
        db.query(func.max(TradeObservation.period))
        .filter(TradeObservation.hs_code == hs_code, TradeObservation.flow == "IMPORT", TradeObservation.is_active.is_(True))
        .scalar()
        or "2023"
    )
    # Aggregate in SQL: the table holds millions of rows, so never load them into Python.
    base_imp = (
        TradeObservation.flow == "IMPORT",
        TradeObservation.period == latest_per_global,
        TradeObservation.is_active.is_(True),
    )
    hs_totals = (
        db.query(TradeObservation.hs_code, func.sum(TradeObservation.trade_value_usd))
        .filter(*base_imp)
        .group_by(TradeObservation.hs_code)
        .all()
    )
    top_hs_rows = sorted(hs_totals, key=lambda r: r[1] or 0.0, reverse=True)
    active_hs_codes = list(dict.fromkeys([hs_code] + [r[0] for r in top_hs_rows]))[:6]
    hs_names = {h.code: h for h in db.query(HSCode).filter(HSCode.code.in_(active_hs_codes)).all()}
    top_countries = (
        db.query(TradeObservation.reporter_iso2, func.sum(TradeObservation.trade_value_usd).label("v"))
        .filter(*base_imp, TradeObservation.hs_code.in_(active_hs_codes))
        .group_by(TradeObservation.reporter_iso2)
        .order_by(func.sum(TradeObservation.trade_value_usd).desc())
        .limit(12)
        .all()
    )
    top_iso_set = list(dict.fromkeys([m.country_iso2 for m in opp.items[:10]] + [r[0] for r in top_countries]))[:10]
    product_country_heatmap = []
    pc_lookup = {
        (r.hs_code, r.reporter_iso2): r
        for r in db.query(TradeObservation).filter(
            *base_imp, TradeObservation.hs_code.in_(active_hs_codes), TradeObservation.reporter_iso2.in_(top_iso_set)
        )
    }
    for code in active_hs_codes:
        h_obj = hs_names.get(code)
        for iso in top_iso_set:
            rec = pc_lookup.get((code, iso))
            if rec:
                product_country_heatmap.append(
                    {
                        "hs_code": code,
                        "hs_title": h_obj.title[:28] if h_obj else code,
                        "iso2": iso,
                        "country": country_map[iso].name if iso in country_map else iso,
                        "import_value_m": round((rec.trade_value_usd * fx) / 1e6, 2),
                    }
                )

    # Heatmap 4: Tariff by country matrix
    tariff_country_heatmap = [
        {
            "iso2": m.country_iso2,
            "country": m.country_name,
            "mfn_pct": m.mfn_duty_pct,
            "effective_pct": m.effective_duty_pct,
            "saving_pts": round(max(0.0, m.mfn_duty_pct - m.effective_duty_pct), 1),
            "vat_pct": country_map[m.country_iso2].standard_vat_pct if m.country_iso2 in country_map else 15.0,
        }
        for m in opp.items[:12]
    ]

    # Heatmap 5: Margin heatmap (country x Incoterm FOB / CIF / DDP)
    margin_heatmap = []
    for m in opp.items[:10]:
        fob_m = round(m.scores.margin_pct + 2.4, 1)
        cif_m = round(m.scores.margin_pct, 1)
        ddp_m = round(m.scores.margin_pct - (country_map[m.country_iso2].standard_vat_pct * 0.15 if m.country_iso2 in country_map else 2.0), 1)
        margin_heatmap.append(
            {
                "iso2": m.country_iso2,
                "country": m.country_name,
                "FOB": fob_m,
                "CIF": cif_m,
                "DDP": ddp_m,
            }
        )

    # Heatmap 6: Seasonality (Quarter x Country relative demand index centered at 100 from seasonal_peak_quarter)
    obs_peak_map = {r.reporter_iso2: r.seasonal_peak_quarter for r in imports_hist}
    seasonality_heatmap = []
    quarters = ["Q1", "Q2", "Q3", "Q4"]
    for m in opp.items[:10]:
        peak = obs_peak_map.get(m.country_iso2, "Q3-Q4")
        for q in quarters:
            idx_val = 122 if q in peak else (104 if "Q1-Q4" in peak else 88)
            seasonality_heatmap.append(
                {"iso2": m.country_iso2, "country": m.country_name, "quarter": q, "index_pct": idx_val}
            )

    # Treemap of top HS chapters
    chap_totals: dict[str, dict] = {}
    all_hs_map = {h.code: h for h in db.query(HSCode).all()}
    for code, total in hs_totals:
        h_obj = all_hs_map.get(code)
        ch = h_obj.chapter if h_obj else code[:2]
        title = (h_obj.chapter_title or h_obj.sector or f"Chapter {ch}") if h_obj else f"Chapter {ch}"
        entry = chap_totals.setdefault(ch, {"chapter": f"Ch. {ch} · {title[:26]}", "value": 0.0, "codes": set()})
        entry["value"] += round((total or 0.0) * fx, 2)
        entry["codes"].add(code)
    treemap_chapters = [
        {"chapter": v["chapter"], "value": round(v["value"], 2), "hs_count": len(v["codes"])}
        for v in sorted(chap_totals.values(), key=lambda x: x["value"], reverse=True)[:10]
    ]

    # Sankey of trade routes (Origin -> Region -> Top Destination)
    sankey_nodes_set = {f"Origin: {country_map[origin_u].name if origin_u in country_map else origin_u}"}
    sankey_links: list[dict] = []
    origin_node = f"Origin: {country_map[origin_u].name if origin_u in country_map else origin_u}"
    reg_sums: dict[str, float] = {}
    for m in opp.items[:10]:
        val_m = round((m.import_value_usd * fx) / 1e6, 2)
        if val_m <= 0:
            continue
        reg_node = f"Region: {m.region}"
        dest_node = f"{m.country_iso2} · {m.country_name}"
        sankey_nodes_set.add(reg_node)
        sankey_nodes_set.add(dest_node)
        reg_sums[reg_node] = round(reg_sums.get(reg_node, 0.0) + val_m, 2)
        sankey_links.append({"source": reg_node, "target": dest_node, "value": val_m})
    for reg_node, r_val in reg_sums.items():
        sankey_links.append({"source": origin_node, "target": reg_node, "value": r_val})
    sankey_routes = {
        "nodes": [{"name": n} for n in sankey_nodes_set],
        "links": sankey_links,
    }

    # Radar for market scoring (top 4 destinations across 6 dimensions)
    radar_scoring = {
        "indicators": [
            {"name": "Demand", "max": 100},
            {"name": "Volume", "max": 100},
            {"name": "Growth", "max": 100},
            {"name": "FTA & Duty", "max": 100},
            {"name": "Low Competition", "max": 100},
            {"name": "Low Risk", "max": 100},
        ],
        "series": [
            {
                "country": m.country_name,
                "iso2": m.country_iso2,
                "values": [
                    m.scores.factor_scores.get("demand", m.scores.market_attractiveness),
                    m.scores.factor_scores.get("volume", 50),
                    m.scores.factor_scores.get("growth", 50),
                    m.scores.factor_scores.get("tariff_fta", m.scores.trade_feasibility),
                    m.scores.factor_scores.get("competition", 50),
                    m.scores.factor_scores.get("risk", 70),
                ],
            }
            for m in opp.items[:4]
        ],
    }

    # Competitors
    latest_per = max(by_period.keys(), default=latest_per_global)
    exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == hs_code,
            TradeObservation.flow == "EXPORT",
            TradeObservation.period == latest_per,
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .all()
    )
    tot_exp = sum(e.trade_value_usd for e in exports) or 1.0
    competitor_share_donut = [
        {
            "iso2": e.reporter_iso2,
            "name": country_map[e.reporter_iso2].name if e.reporter_iso2 in country_map else e.reporter_iso2,
            "export_value": round(e.trade_value_usd * fx, 2),
            "share_pct": round((e.trade_value_usd / tot_exp) * 100.0, 1),
            "yoy_pct": round(e.yoy_growth_pct, 1),
        }
        for e in exports
    ]

    unit_price_scatter = [
        {
            "iso2": m.country_iso2,
            "country": m.country_name,
            "import_value_m": round((m.import_value_usd * fx) / 1e6, 2),
            "unit_value": round(m.benchmark_unit_value_usd * fx, 2),
            "yoy_pct": m.yoy_growth_pct,
        }
        for m in opp.items
    ]

    duty_vs_margin_bubble = [
        {
            "iso2": m.country_iso2,
            "country": m.country_name,
            "duty_pct": m.effective_duty_pct,
            "margin_pct": m.scores.margin_pct,
            "import_value_m": round((m.import_value_usd * fx) / 1e6, 2),
            "agreement": m.agreement_name or "MFN",
        }
        for m in opp.items
    ]

    fta_region_map: dict[str, dict[str, int]] = {}
    for m in opp.items:
        bucket = fta_region_map.setdefault(m.region, {"in_force": 0, "pending": 0, "mfn_only": 0})
        if m.agreement_status == "in_force":
            bucket["in_force"] += 1
        elif m.agreement_status == "signed_pending_ratification":
            bucket["pending"] += 1
        else:
            bucket["mfn_only"] += 1
    fta_coverage_by_region = [{"region": reg, **counts} for reg, counts in fta_region_map.items()]

    landed_cost_stacked_bar = []
    for m in opp.items[:6]:
        lc = calculate_landed_cost(
            db,
            LandedCostRequest(
                origin_country=origin_u,
                destination_country=m.country_iso2,
                hs_code=hs_code,
                quantity=100,
                unit_factory_cost_usd=round(m.benchmark_unit_value_usd * 0.68, 2),
                unit_weight_kg=18.0,
                incoterm="CIF",
                display_currency=cur,
            ),
        )
        items_by_prefix = {li.component: li.per_unit_usd * fx for li in lc.line_items}
        landed_cost_stacked_bar.append(
            {
                "country": m.country_name,
                "iso2": m.country_iso2,
                "factory": round(items_by_prefix.get("Ex-Works Manufacturing Cost", 0.0), 2),
                "freight": round(
                    items_by_prefix.get("Origin Inland Freight", 0.0)
                    + items_by_prefix.get("International Ocean/Air Freight", 0.0),
                    2,
                ),
                "insurance": round(items_by_prefix.get("Marine Cargo Insurance", 0.0), 2),
                "duty_cbam": round(
                    sum(v for k, v in items_by_prefix.items() if k.startswith("Import Customs Duty"))
                    + items_by_prefix.get("EU CBAM Carbon Cost", 0.0),
                    2,
                ),
                "margin": round(max(0.0, (m.benchmark_unit_value_usd * fx) - (lc.landed_cost_per_unit_usd * fx)), 2),
            }
        )

    listings = db.query(MarketplaceListing).all()
    cat_counts: dict[str, int] = {}
    for lst in listings:
        cat_counts[lst.category] = cat_counts.get(lst.category, 0) + 1

    rfq_count = db.query(RFQ).count()
    quote_count = db.query(Quotation).count()
    orders = db.query(TradeOrder).all()
    po_issued = sum(1 for o in orders if o.status in {"po_issued", "coo_in_progress", "shipped", "completed"})
    coo_progress = sum(1 for o in orders if o.status in {"coo_in_progress", "shipped", "completed"})
    shipped = sum(1 for o in orders if o.status in {"shipped", "completed"})

    order_status_funnel = [
        {"stage": "Open RFQs", "count": rfq_count},
        {"stage": "Quotations submitted", "count": quote_count},
        {"stage": "POs issued", "count": po_issued},
        {"stage": "CoO & customs", "count": coo_progress},
        {"stage": "Shipped", "count": shipped},
    ]

    month_map: dict[str, dict] = {}
    for o in orders:
        m_key = o.order_month or "2026-12"
        entry = month_map.setdefault(m_key, {"month": m_key, "value": 0.0, "count": 0})
        entry["value"] = round(entry["value"] + o.total_contract_value_usd * fx, 2)
        entry["count"] += 1

    return {
        "report_type": report_type,
        "hs_code": hs_code,
        "hs_title": hs.title if hs else hs_code,
        "origin": origin_u,
        "currency": cur,
        "fx_rate": fx,
        "period_range": [from_year, to_year],
        "demand_trend_line": demand_trend_line,
        "import_pool_area": import_pool_area,
        "top_destination_bar": top_destination_bar,
        "yoy_growth_heatmap": yoy_heatmap,
        "yoy_region_heatmap": yoy_region_heatmap,
        "product_country_heatmap": product_country_heatmap,
        "tariff_country_heatmap": tariff_country_heatmap,
        "margin_heatmap": margin_heatmap,
        "seasonality_heatmap": seasonality_heatmap,
        "treemap_chapters": treemap_chapters,
        "sankey_routes": sankey_routes,
        "radar_scoring": radar_scoring,
        "competitor_share_donut": competitor_share_donut,
        "unit_price_scatter": unit_price_scatter,
        "duty_vs_margin_bubble": duty_vs_margin_bubble,
        "fta_coverage_by_region": fta_coverage_by_region,
        "landed_cost_stacked_bar": landed_cost_stacked_bar,
        "marketplace_by_category": [{"category": k, "count": v} for k, v in cat_counts.items()],
        "order_status_funnel": order_status_funnel,
        "orders_over_time": sorted(month_map.values(), key=lambda x: x["month"]),
    }
