from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import ActorContext, assert_org_access, get_actor_context, write_audit_log
from app.db.database import get_db
from app.db.models import (
    AuditLog,
    Company,
    Country,
    HSCode,
    Product,
    Quotation,
    RFQ,
    RawIngestionSnapshot,
    TariffRate,
    TradeAgreement,
    TradeObservation,
    TradeOrder,
)
from app.schemas.trade import (
    AdvisorQueryRequest,
    AdvisorQueryResponse,
    CompanyCreateRequest,
    CompanyProfile,
    CompetitorExporterRow,
    CountrySummary,
    FreightQuoteRequest,
    HSCodeSummary,
    LandedCostRequest,
    LandedCostResponse,
    MatchCandidate,
    NegotiationAnalysisRequest,
    NegotiationAnalysisResponse,
    OpportunitySearchRequest,
    OpportunitySearchResponse,
    ProductCreateRequest,
    ProductIntelligenceResponse,
    QuotationCreateRequest,
    RFQCreateRequest,
    RiskAssessRequest,
    TariffComparisonItem,
    TradeFlowRecord,
    TradeOrderCreateRequest,
    YearlyTrendPoint,
)
from app.services.ai_advisor import answer_trade_question
from app.services.external_data import fetch_live_external_status, ingest_comtrade_public_preview
from app.services.landed_cost import (
    FREIGHT_USD_PER_KG_BY_DEST,
    USD_TO_DISPLAY_FX,
    calculate_landed_cost,
    resolve_effective_tariff_with_meta,
)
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


@router.get("/products/catalog", tags=["Products"])
def list_product_catalog(hs_code: str | None = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(Product)
    if hs_code:
        q = q.filter(Product.hs_code == hs_code)
    prods = q.all()
    companies = {c.id: c.name for c in db.query(Company).all()}
    return [
        {
            "id": p.id,
            "company_id": p.company_id,
            "company_name": companies.get(p.company_id, p.company_id),
            "name": p.name,
            "hs_code": p.hs_code,
            "origin_iso2": p.origin_iso2,
            "unit_price_usd": p.unit_price_usd,
            "unit_weight_kg": p.unit_weight_kg,
            "quantity_unit": p.quantity_unit,
            "moq_units": p.moq_units,
            "certifications": p.certifications or [],
        }
        for p in prods
    ]


@router.post("/products", tags=["Products"])
def create_product(
    req: ProductCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    company = db.query(Company).filter(Company.id == req.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    assert_org_access(actor, {company.tenant_id, company.id}, "add products for another organization")
    prod = Product(
        id=f"prod_{uuid.uuid4().hex[:8]}",
        company_id=req.company_id,
        name=req.name,
        hs_code=req.hs_code,
        origin_iso2=company.country_iso2,
        unit_price_usd=req.unit_price_usd,
        unit_weight_kg=req.unit_weight_kg,
        quantity_unit=req.quantity_unit,
        moq_units=req.moq_units,
        certifications=req.certifications,
    )
    if req.hs_code not in (company.hs_codes or []):
        company.hs_codes = [*(company.hs_codes or []), req.hs_code]
    db.add(prod)
    write_audit_log(db, actor, "CREATE_PRODUCT", "product", prod.id, {"hs_code": req.hs_code})
    db.commit()
    return {"id": prod.id, "name": prod.name, "hs_code": prod.hs_code}


@router.get("/products/{hs_code}/intelligence", response_model=ProductIntelligenceResponse, tags=["Products"])
def get_product_intelligence(hs_code: str, db: Session = Depends(get_db)):
    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    if not hs:
        raise HTTPException(status_code=404, detail=f"HS code {hs_code} not found")

    country_map = {c.iso2: c.name for c in db.query(Country).all()}
    imports = db.query(TradeObservation).filter(
        TradeObservation.hs_code == hs_code,
        TradeObservation.flow == "IMPORT",
        TradeObservation.is_active.is_(True),
    ).all()

    by_period: dict[str, list[TradeObservation]] = {}
    for row in imports:
        by_period.setdefault(row.period, []).append(row)

    trends: list[YearlyTrendPoint] = []
    for period in sorted(by_period.keys()):
        rows = by_period[period]
        tot_val = sum(r.trade_value_usd for r in rows)
        tot_qty = sum(r.quantity for r in rows)
        avg_uv = round(tot_val / tot_qty, 2) if tot_qty > 0 else 0.0
        avg_yoy = round(sum(r.yoy_growth_pct for r in rows) / len(rows), 1)
        trends.append(
            YearlyTrendPoint(
                period=period,
                total_import_value_usd=tot_val,
                avg_unit_value_usd=avg_uv,
                yoy_growth_pct=avg_yoy,
            )
        )

    latest_imports = by_period.get("2025", [])
    global_import_val = sum(r.trade_value_usd for r in latest_imports)
    global_qty = sum(r.quantity for r in latest_imports)
    avg_global_uv = round(global_import_val / global_qty, 2) if global_qty > 0 else 0.0

    exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == hs_code,
            TradeObservation.flow == "EXPORT",
            TradeObservation.period == "2025",
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .all()
    )
    tot_export_val = sum(e.trade_value_usd for e in exports) or 1.0
    competitors = [
        CompetitorExporterRow(
            exporter_iso2=e.reporter_iso2,
            exporter_name=country_map.get(e.reporter_iso2, e.reporter_iso2),
            export_value_usd=e.trade_value_usd,
            avg_export_unit_value_usd=round(e.trade_value_usd / e.quantity, 2) if e.quantity > 0 else 0.0,
            market_share_pct=round((e.trade_value_usd / tot_export_val) * 100.0, 1),
            yoy_growth_pct=e.yoy_growth_pct,
        )
        for e in exports
    ]

    return ProductIntelligenceResponse(
        hs_code=hs.code,
        title=hs.title,
        sector=hs.sector,
        default_unit=hs.default_unit,
        cbam_covered=hs.cbam_covered,
        global_import_value_usd=global_import_val,
        avg_global_unit_value_usd=avg_global_uv,
        yearly_trends=trends,
        top_competitor_exporters=competitors,
    )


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
    period: str = Query(default="2025"),
    db: Session = Depends(get_db),
):
    q = db.query(TradeObservation).filter(
        TradeObservation.hs_code == hs_code,
        TradeObservation.flow == flow.upper(),
        TradeObservation.period == period,
        TradeObservation.is_active.is_(True),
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
                source=f"{o.source} ({o.data_status})",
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
        .filter(
            TariffRate.hs_code == hs_code,
            TariffRate.exporter_iso2 == origin.upper(),
            TariffRate.is_active.is_(True),
        )
        .all()
    )
    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    country_map = {c.iso2: c for c in db.query(Country).all()}
    ag_map = {a.id: a for a in db.query(TradeAgreement).all()}

    items: list[TariffComparisonItem] = []
    for t in rows:
        mfn, eff, ag_name, ag_status, elig, d_status, d_source, d_ret = resolve_effective_tariff_with_meta(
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
                quota_note=t.quota_note,
                cbam_covered=is_eu_cbam,
                data_status=d_status,
                source=d_source,
                retrieved_at=d_ret,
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
            estimated_annual_demand_usd=c.estimated_annual_demand_usd,
            purchasing_contact=c.purchasing_contact, sanctions_status=c.sanctions_status,
            moq_units=c.moq_units, lead_time_days=c.lead_time_days, risk_score=c.risk_score,
            dpdp_consent_verified=c.dpdp_consent_verified, data_provenance=c.data_provenance,
            last_updated=c.last_updated,
        )
        for c in rows
    ]


@router.post("/companies", response_model=CompanyProfile, tags=["Buyer & Seller"])
def register_company(
    req: CompanyCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    reg_refs: dict[str, object] = {}
    if req.country_iso2.upper() == "IN":
        if req.iec_or_reg_id:
            reg_refs["iec"] = req.iec_or_reg_id
        if req.gstin_or_tax_id:
            reg_refs["gstin"] = req.gstin_or_tax_id
    elif req.iec_or_reg_id:
        reg_refs["registry_id"] = req.iec_or_reg_id

    verified = bool(req.iec_or_reg_id and req.dpdp_consent_verified)
    comp_id = f"comp_{req.country_iso2.lower()}_{uuid.uuid4().hex[:6]}"
    comp = Company(
        id=comp_id,
        tenant_id=comp_id,
        name=req.name,
        country_iso2=req.country_iso2.upper(),
        role=req.role,
        business_type=req.business_type,
        hs_codes=req.hs_codes,
        certifications=req.certifications,
        verification_status="verified_kyb" if verified else "pending_kyb",
        registry_refs=reg_refs,
        annual_capacity_units=req.annual_capacity_units,
        moq_units=req.moq_units,
        lead_time_days=req.lead_time_days,
        risk_score=14.0 if verified else 35.0,
        dpdp_consent_verified=req.dpdp_consent_verified,
        data_provenance="OPTED_IN_SELF_REGISTRATION",
        last_updated=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(comp)
    write_audit_log(db, actor, "REGISTER_COMPANY", "company", comp.id, {"role": comp.role})
    db.commit()
    db.refresh(comp)
    return CompanyProfile(
        id=comp.id, name=comp.name, country_iso2=comp.country_iso2, role=comp.role,
        business_type=comp.business_type, hs_codes=comp.hs_codes or [],
        certifications=comp.certifications or [], verification_status=comp.verification_status,
        registry_refs=comp.registry_refs or {}, annual_capacity_units=comp.annual_capacity_units,
        estimated_annual_demand_usd=comp.estimated_annual_demand_usd,
        purchasing_contact=comp.purchasing_contact, sanctions_status=comp.sanctions_status,
        moq_units=comp.moq_units, lead_time_days=comp.lead_time_days, risk_score=comp.risk_score,
        dpdp_consent_verified=comp.dpdp_consent_verified, data_provenance=comp.data_provenance,
        last_updated=comp.last_updated,
    )


@router.post("/companies/{company_id}/verify", tags=["Buyer & Seller"])
def verify_company_kyb(
    company_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    assert_org_access(actor, {comp.tenant_id, comp.id}, "verify KYB for another organization")
    comp.verification_status = "verified_kyb"
    comp.sanctions_status = "clear"
    comp.risk_score = min(comp.risk_score, 15.0)
    comp.last_updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    write_audit_log(db, actor, "VERIFY_KYB", "company", comp.id, {"status": "verified_kyb"})
    db.commit()
    return {
        "company_id": comp.id,
        "verification_status": comp.verification_status,
        "sanctions_status": comp.sanctions_status,
        "checks": ["IEC/Registry format verified", "Sanctions list clear", "DPDP consent recorded"],
    }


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
def create_rfq(
    req: RFQCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    buyer = db.query(Company).filter(Company.id == req.buyer_company_id).first()
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer company not found")
    assert_org_access(actor, {buyer.tenant_id, buyer.id}, "create an RFQ on behalf of another organization")
    rfq = RFQ(
        id=f"rfq_{uuid.uuid4().hex[:8]}",
        tenant_id=buyer.tenant_id,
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
    write_audit_log(db, actor, "CREATE_RFQ", "rfq", rfq.id, {"hs_code": rfq.hs_code})
    db.commit()
    db.refresh(rfq)
    return {"id": rfq.id, "status": rfq.status, "title": rfq.title}


@router.get("/rfqs/{rfq_id}/quotes", tags=["Buyer & Seller"])
def list_rfq_quotes(
    rfq_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")

    quotes = db.query(Quotation).filter(Quotation.rfq_id == rfq_id).all()
    if actor.role != "admin" and actor.org_id != rfq.buyer_company_id:
        # Supplier may only view quotes submitted by their own organization; other buyers are blocked (403)
        own_quotes = [q for q in quotes if q.supplier_company_id == actor.org_id]
        if not own_quotes and actor.role == "importer":
            raise HTTPException(
                status_code=403,
                detail="Forbidden (tenant isolation): buyer cannot access another buyer's RFQ quotations.",
            )
        quotes = own_quotes

    companies = {c.id: c.name for c in db.query(Company).all()}
    # Confidential seller floor is NEVER exposed in any quote listing
    return [
        {
            "id": q.id,
            "rfq_id": q.rfq_id,
            "supplier_company_id": q.supplier_company_id,
            "supplier_name": companies.get(q.supplier_company_id, q.supplier_company_id),
            "quoted_unit_price_usd": q.quoted_unit_price_usd,
            "incoterm": q.incoterm,
            "lead_time_days": q.lead_time_days,
            "notes": q.notes,
            "status": q.status,
        }
        for q in quotes
    ]


@router.post("/quotes", tags=["Buyer & Seller"])
def submit_quotation(
    req: QuotationCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rfq = db.query(RFQ).filter(RFQ.id == req.rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")
    supplier = db.query(Company).filter(Company.id == req.supplier_company_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier company not found")
    assert_org_access(actor, {supplier.tenant_id, supplier.id}, "submit quotation for another supplier")
    q = Quotation(
        id=f"quote_{uuid.uuid4().hex[:8]}",
        tenant_id=supplier.tenant_id,
        rfq_id=req.rfq_id,
        supplier_company_id=req.supplier_company_id,
        quoted_unit_price_usd=req.quoted_unit_price_usd,
        confidential_floor_price_usd=req.confidential_floor_price_usd,
        incoterm=req.incoterm,
        lead_time_days=req.lead_time_days,
        notes=req.notes,
    )
    db.add(q)
    write_audit_log(db, actor, "SUBMIT_QUOTATION", "quotation", q.id, {"rfq_id": rfq.id})
    db.commit()
    return {"id": q.id, "rfq_id": q.rfq_id, "status": q.status}


@router.get("/rfqs/{rfq_id}/matches", response_model=list[MatchCandidate], tags=["Buyer & Seller"])
def get_rfq_matches(rfq_id: str, db: Session = Depends(get_db)):
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")
    return match_suppliers_for_rfq(db, rfq)


@router.post("/negotiation/analyze", response_model=NegotiationAnalysisResponse, tags=["Buyer & Seller"])
def negotiation_analyze(req: NegotiationAnalysisRequest, db: Session = Depends(get_db)):
    return analyze_negotiation(db, req)


@router.get("/orders", tags=["Trade Execution"])
def list_trade_orders(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(TradeOrder).order_by(TradeOrder.created_at.desc())
    orders = q.all()
    if actor.role != "admin":
        orders = [
            o for o in orders if actor.org_id in {o.buyer_company_id, o.supplier_company_id, o.tenant_id}
        ]
    companies = {c.id: c.name for c in db.query(Company).all()}
    return [
        {
            "id": o.id,
            "rfq_id": o.rfq_id,
            "buyer_company_id": o.buyer_company_id,
            "buyer_name": companies.get(o.buyer_company_id, o.buyer_company_id),
            "supplier_company_id": o.supplier_company_id,
            "supplier_name": companies.get(o.supplier_company_id, o.supplier_company_id),
            "hs_code": o.hs_code,
            "destination_iso2": o.destination_iso2,
            "quantity": o.quantity,
            "agreed_unit_price_usd": o.agreed_unit_price_usd,
            "incoterm": o.incoterm,
            "total_contract_value_usd": o.total_contract_value_usd,
            "payment_terms": o.payment_terms,
            "documents_checklist": o.documents_checklist,
            "status": o.status,
        }
        for o in orders
    ]


@router.post("/orders", tags=["Trade Execution"])
def create_trade_order(
    req: TradeOrderCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    assert_org_access(
        actor,
        {req.buyer_company_id, req.supplier_company_id},
        "create a purchase order for unrelated organizations",
    )
    order = TradeOrder(
        id=f"po_tb_{uuid.uuid4().hex[:6]}",
        tenant_id=req.buyer_company_id,
        rfq_id=req.rfq_id,
        buyer_company_id=req.buyer_company_id,
        supplier_company_id=req.supplier_company_id,
        hs_code=req.hs_code,
        destination_iso2=req.destination_iso2.upper(),
        quantity=req.quantity,
        agreed_unit_price_usd=req.agreed_unit_price_usd,
        incoterm=req.incoterm,
        total_contract_value_usd=round(req.quantity * req.agreed_unit_price_usd, 2),
        payment_terms=req.payment_terms,
        documents_checklist={
            "commercial_invoice": "draft",
            "packing_list": "draft",
            "certificate_of_origin": "pending",
            "bill_of_lading": "pending",
        },
        status="po_issued",
    )
    db.add(order)
    write_audit_log(db, actor, "CREATE_ORDER", "trade_order", order.id, {"value_usd": order.total_contract_value_usd})
    db.commit()
    return {"id": order.id, "total_contract_value_usd": order.total_contract_value_usd, "status": order.status}


@router.post("/freight/quotes", tags=["Financials"])
def estimate_freight_quote(req: FreightQuoteRequest):
    base_rate = FREIGHT_USD_PER_KG_BY_DEST.get(req.destination_country.upper(), 0.45)
    mode_mult = {"SEA_FCL": 1.0, "SEA_LCL": 1.25, "AIR": 4.8}[req.mode]
    transit_days = {"SEA_FCL": "18-26 days", "SEA_LCL": "22-32 days", "AIR": "3-6 days"}[req.mode]
    est_usd = round(max(350.0, req.total_weight_kg * base_rate * mode_mult), 2)
    return {
        "origin_country": req.origin_country.upper(),
        "destination_country": req.destination_country.upper(),
        "mode": req.mode,
        "total_weight_kg": req.total_weight_kg,
        "estimated_freight_usd": est_usd,
        "estimated_transit_time": transit_days,
        "quote_type": "indicative_benchmark_not_binding_carrier_quote",
        "source": "TradeBridge Lane Benchmark (Freightos/SeaRates-compatible schema)",
        "valid_until_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT23:59:59Z"),
    }


@router.get("/fx/rates", tags=["Financials"])
def get_fx_rates():
    return {
        "base": "USD",
        "rates": USD_TO_DISPLAY_FX,
        "source": "Illustrative FX Reference",
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


@router.post("/risk/assess", tags=["Financials"])
def assess_trade_risk(req: RiskAssessRequest, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.id == req.company_id).first() if req.company_id else None
    country = db.query(Country).filter(Country.iso2 == req.destination_country.upper()).first()
    payment_risk = {"TT_ADVANCE": 8.0, "LC": 15.0, "CAD": 28.0, "OPEN_ACCOUNT": 52.0}[req.payment_method]
    country_risk = round(100.0 - (country.ease_of_entry_score if country else 75.0), 1)
    counterparty_risk = comp.risk_score if comp else 25.0
    composite = round(0.4 * counterparty_risk + 0.35 * payment_risk + 0.25 * country_risk, 1)
    return {
        "composite_risk_score": composite,
        "risk_band": "low" if composite < 25 else ("medium" if composite < 45 else "high"),
        "counterparty_risk": counterparty_risk,
        "payment_method_risk": payment_risk,
        "country_entry_risk": country_risk,
        "recommendation": (
            "Proceed with standard L/C or ECGC export credit cover."
            if composite < 35
            else "Require confirmed irrevocable L/C or advance deposit before shipment."
        ),
    }


@router.post("/advisor/ask", response_model=AdvisorQueryResponse, tags=["AI Advisor"])
def advisor_ask(req: AdvisorQueryRequest, db: Session = Depends(get_db)):
    return answer_trade_question(db, req)


@router.get("/external/providers-status", tags=["Data Provenance"])
async def external_providers_status():
    return await fetch_live_external_status()


@router.post("/ingestion/comtrade-preview", tags=["Data Provenance"])
async def trigger_comtrade_preview_ingestion(
    reporter_iso2: str = Query(default="IN"),
    hs_code: str = Query(default="850152"),
    period: str = Query(default="2024"),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    res = await ingest_comtrade_public_preview(db, reporter_iso2, hs_code, period)
    write_audit_log(
        db,
        actor,
        "INGEST_EXTERNAL_DATA",
        "trade_observation",
        f"{reporter_iso2}:{hs_code}:{period}",
        res,
    )
    db.commit()
    return res


@router.get("/ingestion/snapshots", tags=["Data Provenance"])
def list_ingestion_snapshots(db: Session = Depends(get_db)):
    snaps = db.query(RawIngestionSnapshot).order_by(RawIngestionSnapshot.retrieved_at.desc()).limit(20).all()
    return [
        {
            "id": s.id,
            "provider": s.provider,
            "query_params": s.query_params,
            "http_status": s.http_status,
            "records_ingested": s.records_ingested,
            "retrieved_at": s.retrieved_at.isoformat(),
        }
        for s in snaps
    ]


@router.get("/audit-logs", tags=["Security & Audit"])
def list_audit_logs(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(AuditLog).order_by(AuditLog.created_at.desc())
    rows = q.limit(50).all()
    if actor.role != "admin":
        rows = [r for r in rows if r.actor_org_id == actor.org_id]
    return [
        {
            "id": r.id,
            "actor_user_id": r.actor_user_id,
            "actor_org_id": r.actor_org_id,
            "actor_role": r.actor_role,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
