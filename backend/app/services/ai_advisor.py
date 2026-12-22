import re
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Company, HSCode, RFQ, TariffRate, TradeAgreement, TradeObservation, TradeScheme
from app.schemas.trade import (
    AdvisorQueryRequest,
    AdvisorQueryResponse,
    OpportunitySearchRequest,
)
from app.services import llm
from app.services.opportunity_engine import find_export_opportunities


def get_advisor_suggested_prompts(
    db: Session,
    hs_code: str | None = None,
    origin_country: str = "IN",
    org_id: str | None = None,
    perspective: str = "exporter",
) -> list[dict]:
    """Generate contextual research prompts tailored to active HS product, tenant organization & role."""
    prompts: list[dict] = []
    comp = db.query(Company).filter(Company.id == org_id).first() if org_id else None
    focus_hs = hs_code or (comp.default_hs_code if comp else None)

    target_codes: list[str] = []
    if focus_hs:
        target_codes.append(focus_hs)
    if comp and comp.hs_codes:
        for h in comp.hs_codes:
            if h not in target_codes:
                target_codes.append(h)

    active_codes = (
        db.query(TradeObservation.hs_code)
        .filter(TradeObservation.is_active.is_(True))
        .distinct()
        .limit(4)
        .all()
    )
    for (c,) in active_codes:
        if c not in target_codes:
            target_codes.append(c)

    origin_u = (comp.country_iso2 if comp else origin_country).upper()
    role_phrase = perspective.replace("_", " ")

    for code in target_codes[:4]:
        hs = db.query(HSCode).filter(HSCode.code == code).first()
        if not hs:
            continue
        if hs.cbam_covered:
            prompts.append(
                {
                    "hs_code": code,
                    "prompt": f"As a {role_phrase} in {origin_u}, how do EU CBAM carbon costs & MRV verification affect HS {code}?",
                }
            )
        else:
            prompts.append(
                {
                    "hs_code": code,
                    "prompt": f"Where should a {role_phrase} from {origin_u} sell {hs.title[:48]} (HS {code}) for highest margin and volume?",
                }
            )
    return prompts[:4]


def answer_trade_question(db: Session, req: AdvisorQueryRequest, llm_org_id: str | None = None) -> AdvisorQueryResponse:
    """Grounded Trade Advisor: retrieves structured DB facts & calculations, never fabricates."""
    q_lower = req.question.lower()

    hs_code = req.hs_code
    if not hs_code:
        m = re.search(r"\b(\d{6})\b", req.question)
        if m:
            hs_code = m.group(1)

    if not hs_code:
        # Match against active HS titles stored in DB
        active_hs = (
            db.query(HSCode)
            .join(TradeObservation, TradeObservation.hs_code == HSCode.code)
            .distinct()
            .all()
        )
        for cand in active_hs:
            words = [w for w in re.split(r"\W+", cand.title.lower()) if len(w) > 4]
            if any(w in q_lower for w in words):
                hs_code = cand.code
                break
        if not hs_code and active_hs:
            hs_code = active_hs[0].code

    if not hs_code:
        hs_code = "850152"

    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    if not hs:
        return AdvisorQueryResponse(
            question=req.question,
            answer=f"No trade records are currently ingested for HS code {hs_code}. Run the ingestion pipeline or choose an active HS code.",
            cited_records=[],
            recommended_next_actions=["Run live UN Comtrade ingestion for the target HS code."],
            grounding_note="Deterministic structured lookup from TradeBridge database.",
        )

    opps = find_export_opportunities(
        db,
        OpportunitySearchRequest(
            origin_country=req.origin_country,
            hs_code=hs_code,
            perspective=req.perspective,
            quantity=1000,
            page=1,
            pageSize=10,
        ),
    )

    top_markets = opps.items[:3]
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
            f"({best.yoy_growth_pct:+.1f}% YoY), estimated landed cost **${best.scores.estimated_landed_unit_cost_usd}/unit** "
            f"vs **${best.benchmark_unit_value_usd}/unit** benchmark ({best.effective_duty_pct}% effective duty)."
        )
        if len(top_markets) > 1:
            runners = ", ".join(
                f"{m.country_name} ({m.scores.overall_priority_score}/100, {m.effective_duty_pct}% duty)"
                for m in top_markets[1:]
            )
            lines.append(f"2. **Next strongest destinations:** {runners}.")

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
    schemes = (
        db.query(TradeScheme)
        .filter(
            TradeScheme.country_iso2.in_([req.origin_country.upper(), "ALL"]),
            TradeScheme.hs_chapter.in_([hs.chapter, "ALL"]),
        )
        .limit(4)
        .all()
    )
    if schemes:
        scheme_txt = "; ".join(f"{s.title} ({s.benefit_value})" for s in schemes)
        lines.append(f"6. **Applicable Schemes, Grants & Bottlenecks:** {scheme_txt}.")
    if open_rfqs:
        lines.append(
            f"7. **Verified Opted-In Buyer Demand:** {len(open_rfqs)} open RFQ(s) currently active in the marketplace."
        )

    answer_text = "\n\n".join(lines)
    note = (
        "All figures above are retrieved directly from TradeBridge's structured trade, tariff, "
        "and opted-in RFQ tables."
    )
    engine = "deterministic"
    if llm_org_id and llm.configured():
        if not llm.within_quota(llm_org_id):
            note += " (AI wording skipped: hourly limit reached.)"
        else:
            import json

            facts = answer_text + "\n\nCited records (JSON): " + json.dumps(cited, default=str)
            wording = llm.ask(req.question, facts)
            invented = llm.ungrounded_numbers(wording, facts) if wording else []
            if wording and invented:
                note += f" (AI wording discarded: it contained figures not in the records: {', '.join(f'{v:g}' for v in invented[:3])}.)"
            elif wording:
                answer_text, engine = wording, llm.model_name()
                note = (
                    f"Worded by {engine} from the cited TradeBridge records only (the model was told not to add numbers). "
                    "Check key figures against the cited records before relying on them."
                )
    return AdvisorQueryResponse(
        question=req.question,
        answer=answer_text,
        engine=engine,
        cited_records=cited,
        recommended_next_actions=[
            "Run a Landed Cost simulation with your exact FOB price and Incoterm 2020.",
            "Verify Rules of Origin & required product certifications before quoting.",
            f"Check {len(open_rfqs)} open buyer RFQ(s) in the Marketplace tab." if open_rfqs else "Publish your verified company profile to receive matching buyer RFQs.",
        ],
        grounding_note=note,
    )
