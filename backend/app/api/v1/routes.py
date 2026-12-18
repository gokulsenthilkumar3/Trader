import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import (
    Company,
    Country,
    HSCode,
    Product,
    RFQ,
    TariffRate,
    TradeAgreement,
    TradeObservation,
)
from app.schemas.trade import (
    AdvisorQueryRequest,
    AdvisorQueryResponse,
    CompanyProfile,
    CountrySummary,
    HSCodeSummary,
    LandedCostRequest,
    LandedCostResponse,
    MatchCandidate,
    NegotiationAnalysisRequest,
    NegotiationAnalysisResponse,
    OpportunitySearchRequest,
    OpportunitySearchResponse,
    RFQCreateRequest,
    TariffComparisonItem,
    TradeFlowRecord,
)
from app.services.ai_advisor import answer_trade_question
from app.services.external_data import fetch_live_external_status
from app.services.landed_cost import calculate_landed_cost, resolve_effective_tariff
from app.services.matching_engine import analyze_negotiation, match_suppliers_for_rfq
from app.services.opportunity_engine import find_export_opportunities

router = APIRouter()


@router.get("/countries", response_model=list[CountrySummary], tags=["Reference"])
def list_countries(db: Session = Depends(get_db)):
    rows = db.query(Country).order_by(Country.name.asc()).all()
    return [
        CountrySummary(
            iso2=c.iso2, iso3=c.iso3, name=c.name, region=c.region,
            currency=c.currency, fx_to_usd=c.fx_to_usd,
            standard_vat_pct=c.standard_vat_pct, is_reexport_hub=c.is_reexport_hub,
            customs_disclosure_policy=c.customs_disclosure_policy,
            ease_of_entry_score=c.ease_of_entry_score,
        )
        for c in rows
    ]


@router.get("/products/search", response_model=list[HSCodeSummary], tags=["Products"])
def search_hs_codes(q: str = Query(default="", description="Search HS code or keyword"), db: Session = Depends(get_db)):
    query = db.query(HSCode)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            (HSCode.code.ilike(term)) | (HSCode.title.ilike(term)) | (HSCode.sector.ilike(term))
        )
    rows = query.order_by(HSCode.code.asc()).all()
    return [
        HSCodeSummary(
            code=h.code, revision=h.revision, chapter=h.chapter, title=h.title,
            sector=h.sector, default_unit=h.default_unit, cbam_covered=h.cbam_covered,
            cbam_default_intensity_tco2_per_ton=h.cbam_default_intensity_tco2_per_ton,
            india_export_strength_score=h.india_export_strength_score,
        )
        for h in rows
    ]


@router.get("/hs-codes/{code}", response_model=HSCodeSummary, tags=["Products"])
def get_hs_code(code: str, db: Session = Depends(get_db)):
    h = db.query(HSCode).filter(HSCode.code == code).first()
    if not h:
        raise HTTPException(status_code=404, detail=f"HS code {code} not found")
    return HSCodeSummary(
        code=h.code, revision=h.revision, chapter=h.chapter, title=h.title,
        sector=h.sector, default_unit=h.default_unit, cbam_covered=h.cbam_covered,
        cbam_default_intensity_tco2_per_ton=h.cbam_default_intensity_tco2_per_ton,
        india_export_strength_score=h.india_export_strength_score,
    )


@router.get("/trade/flows", response_model=list[TradeFlowRecord], tags=["Global Trade"])
def get_trade_flows(
    hs_code: str = Query(default="850152"),
    reporter: str | None = Query(default=None),
    flow: str = Query(default="IMPORT"),
    db: Session = Depends(get_db),
):
    q = db.query(TradeObservation).filter(
        TradeObservation.hs_code == hs_code,
        TradeObservation.flow == flow.upper(),
    )
    if reporter:
        q = q.filter(TradeObservation.reporter_iso2 == reporter.upper())
    obs_list = q.order_by(TradeObservation.trade_value_usd.desc()).all()

    country_map = {c.iso2: c for c in db.query(Country).all()}
    result: list[TradeFlowRecord] = []
    for o in obs_list:
        c = country_map.get(o.reporter_iso2)
        unit_val = round(o.trade_value_usd / o.quantity, 2) if o.quantity > 0 else None
        result.append(
            TradeFlowRecord(
                reporter_iso2=o.reporter_iso2,
                reporter_name=c.name if c else o.reporter_iso2,
                partner_iso2=o.partner_iso2,
                flow=o.flow,
                hs_code=o.hs_code,
                classification_version=o.classification_version,
                period=o.period,
                trade_value_usd=o.trade_value_usd,
                net_weight_kg=o.net_weight_kg,
                quantity=o.quantity,
                quantity_unit=o.quantity_unit,
                unit_value_usd=unit_val,
                yoy_growth_pct=o.yoy_growth_pct,
                import_dependency_pct=o.import_dependency_pct,
                supplier_concentration_hhi=o.supplier_concentration_hhi,
                is_reexport_hub=c.is_reexport_hub if c else False,
                source=o.source,
                source_updated_at=o.source_updated_at,
            )
        )
    return result


@router.post("/opportunities/search", response_model=OpportunitySearchResponse, tags=["Opportunities"])
def search_opportunities(req: OpportunitySearchRequest, db: Session = Depends(get_db)):
    return find_export_opportunities(db, req)


@router.post("/landed-cost/calculate", response_model=LandedCostResponse, tags=["Financials"])
def compute_landed_cost(req: LandedCostRequest, db: Session = Depends(get_db)):
    return calculate_landed_cost(db, req)


@router.get("/tariffs/compare", response_model=list[TariffComparisonItem], tags=["FTA & Tariffs"])
def compare_tariffs(
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    apply_preferential_fta: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(TariffRate)
        .filter(TariffRate.hs_code == hs_code, TariffRate.exporter_iso2 == origin.upper())
        .all()
    )
    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    country_map = {c.iso2: c for c in db.query(Country).all()}
    ag_map = {a.id: a for a in db.query(TradeAgreement).all()}

    items: list[TariffComparisonItem] = []
    for t in rows:
        mfn, eff, ag_name, ag_status, elig = resolve_effective_tariff(
            db, origin, t.importer_iso2, hs_code, apply_preferential_fta
        )
        imp = country_map.get(t.importer_iso2)
        ag = ag_map.get(t.agreement_id) if t.agreement_id else None
        is_eu_cbam = bool(hs and hs.cbam_covered and t.importer_iso2 in {"DE", "FR", "IT", "ES", "NL", "BE"})
        items.append(
            TariffComparisonItem(
                exporter_iso2=t.exporter_iso2,
                importer_iso2=t.importer_iso2,
                importer_name=imp.name if imp else t.importer_iso2,
                hs_code=t.hs_code,
                mfn_duty_pct=mfn,
                preferential_duty_pct=t.preferential_duty_pct,
                effective_duty_pct=eff,
                duty_saving_pct_points=round(max(0.0, mfn - eff), 2),
                agreement_id=t.agreement_id,
                agreement_name=ag.name if ag else ag_name,
                agreement_status=ag.status if ag else ag_status,
                eligibility_status=elig,
                rule_of_origin=t.rule_of_origin,
                required_certificates=t.required_certificates or [],
                ntm_requirements=t.ntm_requirements or [],
                cbam_covered=is_eu_cbam,
            )
        )
    return items


@router.get("/agreements", tags=["FTA & Tariffs"])
def list_agreements(db: Session = Depends(get_db)):
    ags = db.query(TradeAgreement).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "exporter_iso2": a.exporter_iso2,
            "partner_iso2_list": a.partner_iso2_list,
            "status": a.status,
            "effective_date": a.effective_date,
            "summary": a.summary,
            "official_reference": a.official_reference,
        }
        for a in ags
    ]


@router.get("/companies", response_model=list[CompanyProfile], tags=["Buyer & Seller"])
def list_companies(
    role: str | None = Query(default=None),
    hs_code: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Company)
    if role:
        q = q.filter(Company.role == role.lower())
    rows = q.all()
    if hs_code:
        rows = [c for c in rows if hs_code in (c.hs_codes or [])]
    return [
        CompanyProfile(
            id=c.id, name=c.name, country_iso2=c.country_iso2, role=c.role,
            business_type=c.business_type, hs_codes=c.hs_codes or [],
            certifications=c.certifications or [], verification_status=c.verification_status,
            registry_refs=c.registry_refs or {}, annual_capacity_units=c.annual_capacity_units,
            moq_units=c.moq_units, lead_time_days=c.lead_time_days, risk_score=c.risk_score,
            dpdp_consent_verified=c.dpdp_consent_verified, data_provenance=c.data_provenance,
        )
        for c in rows
    ]


@router.get("/rfqs", tags=["Buyer & Seller"])
def list_rfqs(hs_code: str | None = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(RFQ)
    if hs_code:
        q = q.filter(RFQ.hs_code == hs_code)
    rows = q.all()
    companies = {c.id: c.name for c in db.query(Company).all()}
    return [
        {
            "id": r.id,
            "buyer_company_id": r.buyer_company_id,
            "buyer_name": companies.get(r.buyer_company_id, r.buyer_company_id),
            "hs_code": r.hs_code,
            "title": r.title,
            "destination_iso2": r.destination_iso2,
            "quantity": r.quantity,
            "target_unit_price_usd": r.target_unit_price_usd,
            "incoterm": r.incoterm,
            "required_certifications": r.required_certifications or [],
            "delivery_window_days": r.delivery_window_days,
            "status": r.status,
        }
        for r in rows
    ]


@router.post("/rfqs", tags=["Buyer & Seller"])
def create_rfq(req: RFQCreateRequest, db: Session = Depends(get_db)):
    buyer = db.query(Company).filter(Company.id == req.buyer_company_id).first()
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer company not found")
    rfq = RFQ(
        id=f"rfq_{uuid.uuid4().hex[:8]}",
        buyer_company_id=req.buyer_company_id,
        hs_code=req.hs_code,
        title=req.title,
        destination_iso2=req.destination_iso2.upper(),
        quantity=req.quantity,
        target_unit_price_usd=req.target_unit_price_usd,
        incoterm=req.incoterm,
        required_certifications=req.required_certifications,
        delivery_window_days=req.delivery_window_days,
        status="open",
    )
    db.add(rfq)
    db.commit()
    db.refresh(rfq)
    return {"id": rfq.id, "status": rfq.status, "title": rfq.title}


@router.get("/rfqs/{rfq_id}/matches", response_model=list[MatchCandidate], tags=["Buyer & Seller"])
def get_rfq_matches(rfq_id: str, db: Session = Depends(get_db)):
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")
    return match_suppliers_for_rfq(db, rfq)


@router.post("/negotiation/analyze", response_model=NegotiationAnalysisResponse, tags=["Buyer & Seller"])
def negotiation_analyze(req: NegotiationAnalysisRequest, db: Session = Depends(get_db)):
    return analyze_negotiation(db, req)


@router.post("/advisor/ask", response_model=AdvisorQueryResponse, tags=["AI Advisor"])
def advisor_ask(req: AdvisorQueryRequest, db: Session = Depends(get_db)):
    return answer_trade_question(db, req)


@router.get("/external/providers-status", tags=["Data Provenance"])
async def external_providers_status():
    return await fetch_live_external_status()
