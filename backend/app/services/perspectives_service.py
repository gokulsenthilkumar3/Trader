from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Country, HSCode, TradeObservation, TradeScheme
from app.schemas.trade import FinancialPerspective, OpportunitySearchRequest
from app.services.opportunity_engine import find_export_opportunities

PERSPECTIVE_META: dict[str, dict] = {
    "exporter": {
        "headline": "Export Expansion & Margin Command",
        "subheadline": "Prioritizing net FOB/CIF margin, preferential FTA duty cuts, export remission schemes & low-competition volume markets.",
        "charts": ["product_country_heatmap", "radar_scoring", "top_destination_bar"],
        "action_titles": [
            "Claim RoDTEP / Duty Drawback remission",
            "Verify Rules of Origin for 0% FTA duty",
            "Lock in high-volume low-competition lane",
        ],
    },
    "importer": {
        "headline": "Sourcing & Customs Landed-Cost Control",
        "subheadline": "Minimizing CIF-to-warehouse landed duty, CBAM surcharge exposure, and supplier concentration risk.",
        "charts": ["tariff_country_heatmap", "landed_cost_stacked_bar", "competitor_share_donut"],
        "action_titles": [
            "Request MRV / e-CoO from upstream suppliers",
            "Audit MFN vs DCTS/CETA duty savings",
            "Diversify origin concentration risk",
        ],
    },
    "manufacturer": {
        "headline": "Factory Capacity, BoM Drawback & Grant Desk",
        "subheadline": "Aligning plant capacity, production-linked incentives (PLI), raw-material drawbacks & OEM buyer specs.",
        "charts": ["treemap_chapters", "seasonality_heatmap", "demand_trend_line"],
        "action_titles": [
            "File Brand-Rate Duty Drawback on inputs",
            "Benchmark unit cost vs global export peers",
            "Match certified plant capacity to open RFQs",
        ],
    },
    "distributor": {
        "headline": "Wholesale Spread & Inventory Velocity Desk",
        "subheadline": "Balancing MOQ flexibility, lead-time variance, bonded stock turns & multi-country wholesale spreads.",
        "charts": ["margin_heatmap", "sankey_routes", "unit_price_scatter"],
        "action_titles": [
            "Target markets with >10% benchmark price gap",
            "Verify ISF/UL/CE pre-clearance readiness",
            "Establish regional bonded safety buffer",
        ],
    },
    "retailer": {
        "headline": "Final Shelf Pricing & Warranty Assurance",
        "subheadline": "Tracking tax-inclusive DDP cost, seasonal demand peaks, and cross-border RMA turnaround.",
        "charts": ["seasonality_heatmap", "duty_vs_margin_bubble", "demand_trend_line"],
        "action_titles": [
            "Plan stock ahead of peak Q3-Q4 demand",
            "Audit recoverable VAT & last-mile costs",
            "Enforce spare-parts SLA with distributors",
        ],
    },
    "freight_forwarder": {
        "headline": "Corridor Volume, Weight & Customs Documentation",
        "subheadline": "Optimizing container load factors, Sea FCL/LCL vs Air unit economics, and port dwell times.",
        "charts": ["sankey_routes", "order_status_funnel", "top_destination_bar"],
        "action_titles": [
            "Audit highest-tonnage lanes for FCL consolidation",
            "Verify CoO & ISF 10+2 pre-arrival docs",
            "Add transit SLA buffer on Europe corridors",
        ],
    },
    "end_customer": {
        "headline": "Total Cost of Ownership & Efficiency Grants",
        "subheadline": "Evaluating all-in DDP asset cost, statutory VAT, utility capex rebates & lifetime energy savings.",
        "charts": ["landed_cost_stacked_bar", "unit_price_scatter", "competitor_share_donut"],
        "action_titles": [
            "Verify IE3/IE4/CE plate for capex subsidies",
            "Compare DDP lifecycle value across origins",
            "Confirm spare-parts service coverage",
        ],
    },
}


def build_perspective_brief(
    db: Session,
    perspective: FinancialPerspective,
    hs_code: str,
    origin: str,
    destination: str | None = None,
) -> dict:
    origin_u = origin.upper()
    dest_u = destination.upper() if destination else None
    meta = PERSPECTIVE_META.get(perspective, PERSPECTIVE_META["exporter"])

    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    origin_c = db.query(Country).filter(Country.iso2 == origin_u).first()

    opps = find_export_opportunities(
        db,
        OpportunitySearchRequest(
            origin_country=origin_u,
            hs_code=hs_code,
            quantity=1000,
            perspective=perspective,
            page=1,
            pageSize=30,
        ),
    )

    total_qty = sum(m.import_quantity for m in opps.items)
    total_pool = opps.summary.get("total_import_pool_usd", 0.0)
    top_market = opps.items[0] if opps.items else None

    chap = hs.chapter if hs else hs_code[:2]
    # Query schemes matching origin/dest/ALL, chapter/ALL, and perspective/adjacent
    scheme_rows = db.query(TradeScheme).all()
    filtered_schemes = []
    for s in scheme_rows:
        country_match = s.country_iso2 in {origin_u, dest_u or "", "ALL"}
        chap_match = s.hs_chapter in {chap, "ALL"}
        persp_match = s.perspective == perspective
        if country_match and chap_match and (persp_match or s.perspective == "exporter" and perspective == "manufacturer"):
            filtered_schemes.append(s)

    # Guarantee every perspective sees rich context
    if not filtered_schemes:
        filtered_schemes = [s for s in scheme_rows if s.perspective == perspective] or scheme_rows[:4]

    schemes_and_incentives = [s for s in filtered_schemes if s.kind in {"scheme", "incentive"}]
    grants_and_sponsorships = [s for s in filtered_schemes if s.kind in {"grant", "sponsorship"}]
    operational_problems = [s for s in filtered_schemes if s.kind == "problem"]

    if not operational_problems:
        operational_problems = [s for s in scheme_rows if s.kind == "problem"][:2]

    tailored_kpis = [
        {
            "label": "Active destination demand",
            "value_usd": total_pool,
            "sub": f"{opps.total} tracked markets ({opps.summary.get('period', 'latest')})",
        },
        {
            "label": "Tracked import volume",
            "value_num": total_qty,
            "unit": hs.default_unit if hs else "u",
            "sub": "Cumulative volume across tracked destinations",
        },
        {
            "label": "Top destination opportunity",
            "text": f"{top_market.flag_emoji} {top_market.country_name}" if top_market else "Run live ingestion",
            "sub": (
                f"Score {top_market.scores.overall_priority_score}/100 · Duty {top_market.effective_duty_pct}%"
                if top_market
                else "Click refresh to pull UN Comtrade"
            ),
        },
        {
            "label": "Schemes & bottlenecks",
            "text": f"{len(schemes_and_incentives) + len(grants_and_sponsorships)} benefits · {len(operational_problems)} risks",
            "sub": f"Tailored for {perspective.replace('_', ' ')} ({origin_c.name if origin_c else origin_u})",
        },
    ]

    next_best_actions = [
        {
            "title": title,
            "priority": "High" if idx == 0 else "Medium",
            "context": f"HS {hs_code} ({origin_u}{' -> ' + dest_u if dest_u else ''})",
        }
        for idx, title in enumerate(meta["action_titles"])
    ]

    product_desc = (
        f"HS {hs.code} — {hs.title} (Chapter {hs.chapter}: {hs.chapter_title or hs.sector}). "
        f"Origin strength score: {hs.india_export_strength_score:.0f}/100. "
        f"{'EU CBAM covered.' if hs.cbam_covered else 'Standard customs classification.'}"
        if hs
        else f"HS {hs_code}"
    )

    demand_summary = (
        f"Global import pool totals ${total_pool / 1e6:,.1f}M across {opps.total} markets with "
        f"{total_qty:,.0f} {hs.default_unit if hs else 'u'} annual physical throughput and "
        f"{opps.summary.get('active_fta_count', 0)} preferential FTA corridors in force."
    )

    return {
        "perspective": perspective,
        "headline": meta["headline"],
        "subheadline": meta["subheadline"],
        "product_description": product_desc,
        "demand_summary": demand_summary,
        "recommended_charts": meta["charts"],
        "tailored_kpis": tailored_kpis,
        "next_best_actions": next_best_actions,
        "schemes_and_incentives": schemes_and_incentives,
        "grants_and_sponsorships": grants_and_sponsorships,
        "operational_problems": operational_problems,
    }
