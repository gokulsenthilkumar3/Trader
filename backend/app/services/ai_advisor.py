import re
from sqlalchemy.orm import Session

from app.db.models import HSCode, RFQ, TariffRate, TradeAgreement
from app.schemas.trade import (
    AdvisorQueryRequest,
    AdvisorQueryResponse,
    OpportunitySearchRequest,
)
from app.services.opportunity_engine import find_export_opportunities


def answer_trade_question(db: Session, req: AdvisorQueryRequest) -> AdvisorQueryResponse:
    """Grounded Trade Advisor (Section 7): retrieves structured DB facts & calculations, never fabricates."""
    q_lower = req.question.lower()

    # Resolve HS code either explicitly or via keyword match against catalog
    hs_code = req.hs_code
    if not hs_code:
        m = re.search(r"\b(\d{6})\b", req.question)
        if m:
            hs_code = m.group(1)

    if not hs_code:
        keyword_map = {
            "motor": "850152",
            "inverter": "850440",
            "converter": "850440",
            "pharma": "300490",
            "medic": "300490",
            "shoe": "640399",
            "footwear": "640399",
            "leather": "640399",
            "steel": "720851",
            "cbam": "720851",
            "agri": "843290",
            "farm": "843290",
        }
        for kw, code in keyword_map.items():
            if kw in q_lower:
                hs_code = code
                break

    if not hs_code:
        hs_code = "850152"

    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    if not hs:
        return AdvisorQueryResponse(
            question=req.question,
            answer=(
                f"HS code {hs_code} is not in the active MVP dataset yet. "
                "Supported starter HS codes are 850152 (AC Motors), 850440 (Static Converters), "
                "300490 (Pharmaceuticals), 640399 (Leather Footwear), 720851 (Steel / CBAM), and 843290 (Agri Machinery Parts)."
            ),
            cited_records=[],
            recommended_next_actions=["Select one of the seeded HS codes or ingest live UN Comtrade / WITS data."],
            grounding_note="Deterministic structured lookup; zero fabricated records.",
        )

    opps = find_export_opportunities(
        db,
        OpportunitySearchRequest(
            origin_country=req.origin_country,
            hs_code=hs_code,
            quantity=1000,
        ),
    )

    top_markets = opps.results[:3]
    cited = [
        {
            "country": r.country_name,
            "iso2": r.country_iso2,
            "hs_code": hs_code,
            "import_value_usd": r.import_value_usd,
            "yoy_growth_pct": r.yoy_growth_pct,
            "effective_duty_pct": r.effective_duty_pct,
            "agreement": r.agreement_name,
            "agreement_status": r.agreement_status,
            "landed_unit_cost_usd": r.scores.estimated_landed_unit_cost_usd,
            "benchmark_unit_value_usd": r.benchmark_unit_value_usd,
            "overall_score": r.scores.overall_priority_score,
        }
        for r in top_markets
    ]

    # Check if user specifically asked about FTAs / tariffs / CBAM / certifications / buyers
    tariffs = (
        db.query(TariffRate)
        .filter(TariffRate.exporter_iso2 == req.origin_country.upper(), TariffRate.hs_code == hs_code)
        .all()
    )
    open_rfqs = db.query(RFQ).filter(RFQ.hs_code == hs_code, RFQ.status == "open").all()

    lines: list[str] = [
        f"For **{hs.title} (HS {hs.code})** exported from **{req.origin_country.upper()}**:"
    ]

    if top_markets:
        best = top_markets[0]
        lines.append(
            f"1. **Top-ranked market:** {best.country_name} ({best.country_iso2}) with an overall score of "
            f"**{best.scores.overall_priority_score}/100** — ${best.import_value_usd / 1e6:,.1f}M annual imports "
            f"(+{best.yoy_growth_pct:.1f}% YoY), estimated landed cost **${best.scores.estimated_landed_unit_cost_usd}/unit** "
            f"vs **${best.benchmark_unit_value_usd}/unit** benchmark ({best.effective_duty_pct}% effective duty)."
        )
        if len(top_markets) > 1:
            runners = ", ".join(
                f"{m.country_name} ({m.scores.overall_priority_score}/100, {m.effective_duty_pct}% duty)"
                for m in top_markets[1:]
            )
            lines.append(f"2. **Next strongest destinations:** {runners}.")

    # Highlight FTA / CBAM specifics
    active_ftas = []
    pending_ftas = []
    for t in tariffs:
        if not t.agreement_id:
            continue
        ag = db.query(TradeAgreement).filter(TradeAgreement.id == t.agreement_id).first()
        if not ag:
            continue
        if ag.status == "in_force" and t.preferential_duty_pct is not None:
            active_ftas.append(f"{ag.name} ({t.importer_iso2}: {t.mfn_duty_pct}% -> {t.preferential_duty_pct}%)")
        elif ag.status == "signed_pending_ratification":
            pending_ftas.append(f"{ag.name} ({t.importer_iso2}: signed, MFN {t.mfn_duty_pct}% until ratified)")

    if active_ftas:
        lines.append(f"3. **Active Preferential FTAs:** {'; '.join(active_ftas)}.")
    if pending_ftas:
        lines.append(f"4. **Signed / Pending Ratification:** {'; '.join(pending_ftas)}.")
    if hs.cbam_covered:
        lines.append(
            f"5. **EU CBAM Alert:** HS {hs.code} falls under the EU CBAM definitive phase (2026+). "
            f"Without verified MRV emissions data, EU importers face a default intensity of {hs.cbam_default_intensity_tco2_per_ton} tCO2e/t."
        )
    if open_rfqs:
        lines.append(
            f"6. **Verified Opted-In Buyer Demand:** {len(open_rfqs)} open RFQ(s) currently active in the marketplace."
        )

    return AdvisorQueryResponse(
        question=req.question,
        answer="\n\n".join(lines),
        cited_records=cited,
        recommended_next_actions=[
            "Run a Landed Cost simulation with your exact FOB price and Incoterm 2020.",
            "Verify Rules of Origin & required product certifications before quoting.",
            f"Check {len(open_rfqs)} open buyer RFQ(s) in the Trade Match workspace." if open_rfqs else "Publish your verified company profile to receive matching buyer RFQs.",
        ],
        grounding_note=(
            "All figures above are retrieved directly from TradeBridge's structured trade, tariff, "
            "and opted-in RFQ tables. No buyers, prices, or tariff rates were fabricated."
        ),
    )
