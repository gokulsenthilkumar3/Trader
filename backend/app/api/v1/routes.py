from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import math
import secrets
import time
import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    ActorContext,
    assert_org_access,
    create_access_token,
    make_purpose_token,
    make_invite_token,
    read_invite_token,
    verify_purpose_token,
    send_email,
    login_throttle,
    get_actor_context,
    get_optional_actor,
    hash_password,
    verify_password,
    write_audit_log,
)
from app.db.database import get_db
from app.db.models import (
    AlertRule,
    Notification,
    SanctionsEntry,
    AuditLog,
    Company,
    Country,
    CountryNote,
    DataSource,
    DocumentVault,
    HSCode,
    IngestionJob,
    IntegrationSetting,
    MarketplaceListing,
    OrganizationUser,
    PlatformRole,
    Product,
    Quotation,
    RFQ,
    RawIngestionSnapshot,
    SavedReport,
    TariffRate,
    TradeAgreement,
    TradeObservation,
    TradeOrder,
    TradeScheme,
    UserPreference,
    WebhookDelivery,
)
from app.schemas.trade import (
    AlertCreateRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    TokenOnly,
    AdvisorQueryRequest,
    AdvisorQueryResponse,
    AuthLoginRequest,
    AuthRegisterRequest,
    InviteRequest,
    OrderReasonRequest,
    PaymentConfirmRequest,
    PaymentDeclareRequest,
    OrderResolveRequest,
    KybDecisionRequest,
    AcceptInviteRequest,
    CompanyCreateRequest,
    CompanyProfile,
    CompetitorExporterRow,
    CountriesPaginatedResponse,
    CountrySummary,
    ExportTableRequest,
    FinancialPerspective,
    FreightQuoteRequest,
    HSCodeSummary,
    IntegrationCreateRequest,
    LandedCostRequest,
    LandedCostResponse,
    MarketplaceListingCreateRequest,
    MarketplaceListingItem,
    MatchCandidate,
    NegotiationAnalysisRequest,
    NegotiationAnalysisResponse,
    OpportunitySearchRequest,
    OpportunitySearchResponse,
    OrderDocumentUpdateRequest,
    OrderStatusUpdateRequest,
    OrganizationSummary,
    PerspectiveBriefResponse,
    ProductIntelligenceResponse,
    ProductsPaginatedResponse,
    QuotationCreateRequest,
    QuoteAcceptRequest,
    RFQCreateRequest,
    RiskAssessRequest,
    RoleSummary,
    SavedReportCreateRequest,
    TariffComparisonItem,
    TradeFlowRecord,
    TradeOrderCreateRequest,
    UserPreferenceSchema,
    YearlyTrendPoint,
)
from app.services.ai_advisor import answer_trade_question, get_advisor_suggested_prompts
from app.services.cache_service import cache_service
from app.services.export_service import (
    generate_csv_bytes,
    generate_ics_bytes,
    generate_pdf_bytes,
    generate_xlsx_bytes,
)
from app.services.external_data import (
    ensure_trade_coverage_on_demand,
    fetch_live_external_status,
    get_fx_multiplier,
    get_server_fx_rates,
    ingest_comtrade_public_preview,
    prefetch_portfolio_hs_codes,
)
from app.services import billing, cron
from app.services.notifications import notify
from app.services.scheduled_reports import member_email, send_digest
from app.services.job_queue import (
    create_pending_ingestion_job,
    execute_ingestion_job,
    invalidate_trade_caches,
)
from app.services.landed_cost import (
    LOW_VALUE_USD,
    calculate_landed_cost,
    resolve_effective_tariff_with_meta,
)
from app.services.matching_engine import analyze_negotiation, match_suppliers_for_rfq
from app.services.opportunity_engine import find_export_opportunities
from app.services.perspectives_service import build_perspective_brief
from app.services.reports_service import build_report
from app.services.storage_service import (
    create_signed_download_params,
    read_document_bytes,
    save_document_bytes,
    validate_upload_file,
    verify_signed_download_params,
)
from app.services.wits import EU27
from app.services.webhook_service import dispatch_webhook_event, validate_webhook_target_url

router = APIRouter()


@router.get("/auth/me", tags=["Security & Auth"])
def get_authenticated_actor(actor: ActorContext = Depends(get_actor_context), db: Session = Depends(get_db)):
    """Return resolved organization/role identity, onboarding status and active auth mode."""
    user = db.query(OrganizationUser).filter(OrganizationUser.id == actor.user_id).first()
    company = db.query(Company).filter(Company.id == actor.org_id).first()
    return {
        "user_id": actor.user_id,
        "org_id": actor.org_id,
        "role": actor.role,
        "auth_method": actor.auth_method,
        "auth_mode": settings.auth_mode,
        "email": user.email if user else None,
        "full_name": user.full_name if user else None,
        "email_verified": bool(user and user.email_verified_at),
        "company_name": company.name if company else None,
        "company_country": company.country_iso2 if company else None,
        "verification_status": company.verification_status if company else None,
        "can_transact": bool(company and company.verification_status == "verified_kyb" and not kyb_expired(company)) or actor.role == "admin",
    }


@router.post("/auth/token", tags=["Security & Auth"])
def issue_dev_jwt_token(
    user_id: str = Query(default="demo_user"),
    org_id: str = Query(default="comp_in_kovai_motors"),
    role: str = Query(default="exporter"),
):
    """Issue a signed dev/staging JWT (disabled in jwt_strict production mode)."""
    if settings.auth_mode == "jwt_strict":
        raise HTTPException(
            status_code=403,
            detail="Dev token issuance disabled when TRADEBRIDGE_AUTH_MODE=jwt_strict.",
        )
    token = create_access_token(user_id=user_id, org_id=org_id, role=role)
    return {"access_token": token, "token_type": "bearer"}


@router.post("/auth/login", tags=["Security & Auth"])
def login_account(req: AuthLoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate an organization user via PBKDF2 password check and issue a verified Bearer JWT."""
    email_norm = req.email.strip().lower()
    login_throttle.check(email_norm, request)
    user = db.query(OrganizationUser).filter(OrganizationUser.email == email_norm).first()
    if not user or not user.is_active or not verify_password(req.password, user.password_hash):
        login_throttle.record_failure(email_norm, request)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    login_throttle.reset(email_norm, request)
    token = create_access_token(user_id=user.id, org_id=user.org_id, role=user.role, token_version=user.token_version or 0)
    actor = ActorContext(user_id=user.id, org_id=user.org_id, role=user.role, auth_method="password_jwt")
    write_audit_log(db, actor, "LOGIN_SUCCESS", "organization_user", user.id, {"email": email_norm})
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "org_id": user.org_id,
            "role": user.role,
        },
    }


def kyb_expired(company: Company) -> bool:
    until = company.kyb_valid_until
    if not until:
        return False
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until < datetime.now(timezone.utc)


@router.get("/notifications", tags=["Security & Auth"])
def list_notifications(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    rows = (db.query(Notification).filter(Notification.org_id == actor.org_id).order_by(Notification.created_at.desc()).limit(50).all())
    unread = db.query(Notification).filter(Notification.org_id == actor.org_id, Notification.read_at.is_(None)).count()
    return {"unread": unread, "items": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
                                         "created_at": n.created_at.isoformat(), "read": n.read_at is not None} for n in rows]}


@router.post("/notifications/read-all", tags=["Security & Auth"])
def mark_notifications_read(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    n = (db.query(Notification).filter(Notification.org_id == actor.org_id, Notification.read_at.is_(None))
         .update({"read_at": datetime.now(timezone.utc)}))
    db.commit()
    return {"marked": n}


def _is_org_owner(db: Session, actor: ActorContext) -> bool:
    """The organization's first account (its creator) or a platform admin may manage the team."""
    if actor.role == "admin":
        return True
    first = (db.query(OrganizationUser).filter(OrganizationUser.org_id == actor.org_id, OrganizationUser.is_active.is_(True))
             .order_by(OrganizationUser.created_at.asc(), OrganizationUser.id.asc()).first())
    return bool(first and first.id == actor.user_id)


@router.get("/team", tags=["Security & Auth"])
def list_team(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    members = (db.query(OrganizationUser).filter(OrganizationUser.org_id == actor.org_id)
               .order_by(OrganizationUser.created_at.asc()).all())
    return [{"id": m.id, "email": m.email, "full_name": m.full_name, "role": m.role, "is_active": m.is_active,
             "email_verified": m.email_verified_at is not None} for m in members]


def _active_seats(db: Session, org_id: str) -> int:
    return db.query(OrganizationUser.id).filter(OrganizationUser.org_id == org_id, OrganizationUser.is_active.is_(True)).count()


@router.post("/team/invitations", tags=["Security & Auth"])
def invite_teammate(req: InviteRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    if not _is_org_owner(db, actor):
        raise HTTPException(status_code=403, detail="Only the organization owner can invite teammates.")
    email = req.email.strip().lower()
    existing = db.query(OrganizationUser).filter(OrganizationUser.email == email).first()
    if existing and (existing.is_active or existing.org_id != actor.org_id):
        raise HTTPException(status_code=409, detail="That email already has a TradeBridge account.")
    billing.assert_within(db, actor.org_id, "seats", _active_seats(db, actor.org_id))
    org = db.query(Company).filter(Company.id == actor.org_id).first()
    token = make_invite_token(actor.org_id, email)
    link = f"{settings.public_web_url}/#accept_invite={token}"
    sent = send_email(email, f"You are invited to join {org.name if org else 'a company'} on TradeBridge",
                      f"You have been invited to join {org.name if org else 'a company'} on TradeBridge. "
                      f"Accept within 7 days: {link}")
    write_audit_log(db, actor, "INVITE_TEAMMATE", "organization_user", email, {"org_id": actor.org_id})
    db.commit()
    return {"invited": email, "email_sent": sent, "expires_in_days": 7,
            **({"dev_link": link} if settings.auth_mode != "jwt_strict" and not sent else {})}


@router.post("/auth/accept-invitation", tags=["Security & Auth"])
def accept_invitation(req: AcceptInviteRequest, db: Session = Depends(get_db)):
    if not req.dpdp_consent:
        raise HTTPException(status_code=400, detail="Explicit DPDP Act data consent is required.")
    org_id, email = read_invite_token(req.token)
    org = db.query(Company).filter(Company.id == org_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="This invitation is invalid or has expired.")
    previous = db.query(OrganizationUser).filter(OrganizationUser.email == email).first()
    if previous and (previous.is_active or previous.org_id != org_id):
        raise HTTPException(status_code=409, detail="This invitation was already used. Sign in instead.")
    billing.assert_within(db, org_id, "seats", _active_seats(db, org_id))  # several invitations can be open at once
    if previous:  # a removed teammate rejoining: reuse the row, reset credentials, end any old sessions
        previous.is_active = True
        previous.full_name = req.full_name.strip()
        previous.password_hash = hash_password(req.password)
        previous.token_version = (previous.token_version or 0) + 1
        previous.email_verified_at = datetime.now(timezone.utc)
        write_audit_log(db, ActorContext(user_id=previous.id, org_id=org_id, role=previous.role, auth_method="password_jwt"),
                        "ACCEPT_INVITATION", "organization_user", previous.id, {"org_id": org_id, "rejoined": True})
        db.commit()
        return _session_payload(previous)
    user = OrganizationUser(
        id=f"usr_{uuid.uuid4().hex[:8]}", email=email, full_name=req.full_name.strip(), org_id=org_id,
        role=org.role if org.role in ("exporter", "importer", "distributor") else "exporter",
        password_hash=hash_password(req.password), dpdp_consent_at=datetime.now(timezone.utc), is_active=True,
        email_verified_at=datetime.now(timezone.utc),  # the invite link was delivered to this address
    )
    db.add(user)
    actor = ActorContext(user_id=user.id, org_id=org_id, role=user.role, auth_method="password_jwt")
    write_audit_log(db, actor, "ACCEPT_INVITATION", "organization_user", user.id, {"org_id": org_id})
    db.commit()
    token = create_access_token(user_id=user.id, org_id=user.org_id, role=user.role, token_version=user.token_version or 0)
    return {"access_token": token, "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "org_id": user.org_id, "role": user.role}}


@router.delete("/team/{user_id}", tags=["Security & Auth"])
def remove_teammate(user_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    if not _is_org_owner(db, actor):
        raise HTTPException(status_code=403, detail="Only the organization owner can remove teammates.")
    member = db.query(OrganizationUser).filter(OrganizationUser.id == user_id, OrganizationUser.org_id == actor.org_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="No such teammate in your organization.")
    if member.id == actor.user_id:
        raise HTTPException(status_code=400, detail="You cannot remove your own account.")
    member.is_active = False
    member.token_version = (member.token_version or 0) + 1  # kills their live sessions
    write_audit_log(db, actor, "REMOVE_TEAMMATE", "organization_user", member.id, {})
    db.commit()
    return {"removed": member.id}


@router.post("/auth/register", tags=["Security & Auth"])
def register_account(req: AuthRegisterRequest, db: Session = Depends(get_db)):
    """Register a new verified organization account enforcing DPDP consent."""
    if not req.dpdp_consent:
        raise HTTPException(status_code=400, detail="Explicit DPDP Act data consent is required.")
    email_norm = req.email.strip().lower()
    if db.query(OrganizationUser).filter(OrganizationUser.email == email_norm).first():
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    iso2 = req.country_iso2.strip().upper()
    if not db.query(Country).filter(Country.iso2 == iso2).first():
        raise HTTPException(status_code=400, detail=f"Unknown country '{iso2}'.")
    # Registration always provisions a NEW organization; joining an existing tenant would
    # let anyone read its data, so that requires an invitation flow instead.
    org_id = f"comp_{uuid.uuid4().hex[:10]}"
    db.add(
        Company(
            id=org_id,
            tenant_id=org_id,
            name=req.company_name.strip(),
            country_iso2=iso2,
            role=req.role,
            verification_status="pending_kyb",
            dpdp_consent_verified=True,
            data_provenance="SELF_REGISTERED",
            last_updated=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        )
    )

    user = OrganizationUser(
        id=f"usr_{uuid.uuid4().hex[:8]}",
        email=email_norm,
        full_name=req.full_name.strip(),
        org_id=org_id,
        role=req.role,
        password_hash=hash_password(req.password),
        dpdp_consent_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add(user)
    actor = ActorContext(user_id=user.id, org_id=user.org_id, role=user.role, auth_method="password_jwt")
    write_audit_log(db, actor, "REGISTER_USER", "organization_user", user.id, {"org_id": user.org_id})
    db.commit()
    send_email(
        user.email,
        "Confirm your TradeBridge email",
        f"Welcome to TradeBridge. Confirm your email: {settings.public_web_url}/#verify_email={make_purpose_token('verify_email', user, 86400)}",
    )
    token = create_access_token(user_id=user.id, org_id=user.org_id, role=user.role, token_version=user.token_version or 0)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "org_id": user.org_id,
            "role": user.role,
        },
    }


def _session_payload(user: OrganizationUser, auth_time: int | None = None) -> dict:
    return {
        "access_token": create_access_token(user_id=user.id, org_id=user.org_id, role=user.role, token_version=user.token_version or 0,
                                            auth_time=auth_time),
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "org_id": user.org_id, "role": user.role,
                 "email_verified": user.email_verified_at is not None},
    }


@router.post("/auth/logout", tags=["Security & Auth"])
def logout(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Revoke every outstanding token for this user."""
    user = db.query(OrganizationUser).filter(OrganizationUser.id == actor.user_id).first()
    if user:
        user.token_version = (user.token_version or 0) + 1
        write_audit_log(db, actor, "LOGOUT", "organization_user", user.id, {})
        db.commit()
    return {"ok": True}


@router.post("/auth/refresh", tags=["Security & Auth"])
def refresh_token(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Exchange a still-valid token for a fresh one (call before expiry)."""
    user = db.query(OrganizationUser).filter(OrganizationUser.id == actor.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Session is no longer valid.")
    started = actor.auth_time
    if started is None or time.time() - started > settings.session_max_age_sec:
        raise HTTPException(status_code=401, detail="Your session has reached its maximum length. Please sign in again.")
    return _session_payload(user, auth_time=started)  # the original login time is carried forward, never reset


@router.post("/auth/change-password", tags=["Security & Auth"])
def change_password(req: PasswordChangeRequest, request: Request, db: Session = Depends(get_db),
                    actor: ActorContext = Depends(get_actor_context)):
    user = db.query(OrganizationUser).filter(OrganizationUser.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Not signed in as an account user.")
    login_throttle.check(user.email, request)
    if not verify_password(req.current_password, user.password_hash):
        login_throttle.record_failure(user.email, request)
        raise HTTPException(status_code=403, detail="Current password is incorrect.")
    user.password_hash = hash_password(req.new_password)
    user.token_version = (user.token_version or 0) + 1  # signs out every other session
    write_audit_log(db, actor, "CHANGE_PASSWORD", "organization_user", user.id, {})
    db.commit()
    return _session_payload(user)


@router.post("/auth/password-reset/request", tags=["Security & Auth"])
def password_reset_request(req: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    """Always answers the same way so it cannot be used to discover registered emails."""
    email_norm = req.email.strip().lower()
    login_throttle.check(email_norm, request)
    login_throttle.record_failure(email_norm, request)  # counts toward the rate limit
    user = db.query(OrganizationUser).filter(OrganizationUser.email == email_norm, OrganizationUser.is_active.is_(True)).first()
    if user:
        send_email(user.email, "Reset your TradeBridge password",
                   f"Reset link (valid 30 minutes): {settings.public_web_url}/#reset_password={make_purpose_token('reset_password', user, 1800)}")
    return {"ok": True, "message": "If that email is registered, a reset link has been sent."}


@router.post("/auth/password-reset/confirm", tags=["Security & Auth"])
def password_reset_confirm(req: PasswordResetConfirm, db: Session = Depends(get_db)):
    user = verify_purpose_token("reset_password", req.token, db)
    user.password_hash = hash_password(req.new_password)
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return {"ok": True}


@router.post("/auth/verify-email", tags=["Security & Auth"])
def verify_email(req: TokenOnly, db: Session = Depends(get_db)):
    user = verify_purpose_token("verify_email", req.token, db)
    user.email_verified_at = user.email_verified_at or datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.get("/countries", response_model=CountriesPaginatedResponse, tags=["Reference"])
def list_countries(
    search: str = Query(default=""),
    region: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=300, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(Country)
    if search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            (Country.name.ilike(term)) | (Country.iso2.ilike(term)) | (Country.iso3.ilike(term))
        )
    if region.strip():
        q = q.filter(Country.region == region.strip())

    all_regions = sorted(
        {r[0] for r in db.query(Country.region).distinct().all() if r[0]}
    )
    total = q.count()
    total_pages = max(1, math.ceil(total / pageSize))
    safe_page = min(page, total_pages)
    rows = q.order_by(Country.name.asc()).offset((safe_page - 1) * pageSize).limit(pageSize).all()
    items = [
        CountrySummary(
            iso2=c.iso2, iso3=c.iso3, name=c.name, flag_emoji=c.flag_emoji,
            region=c.region, subregion=c.subregion, income_level=c.income_level,
            capital_city=c.capital_city, latitude=c.latitude, longitude=c.longitude,
            currency=c.currency, fx_to_usd=c.fx_to_usd, standard_vat_pct=c.standard_vat_pct,
            applied_tariff_mean_pct=c.applied_tariff_mean_pct, import_gdp_pct=c.import_gdp_pct,
            is_reexport_hub=c.is_reexport_hub,
            customs_disclosure_policy=c.customs_disclosure_policy,
            ease_of_entry_score=c.ease_of_entry_score, field_sources=c.field_sources,
        )
        for c in rows
    ]
    return CountriesPaginatedResponse(
        items=items, page=safe_page, pageSize=pageSize, total=total, totalPages=total_pages, regions=all_regions
    )


@router.get("/countries/{iso2}", tags=["Reference"])
def get_country_profile(iso2: str, db: Session = Depends(get_db)):
    code = iso2.upper()
    c = db.query(Country).filter(Country.iso2 == code).first()
    if not c:
        raise HTTPException(status_code=404, detail=f"Country {code} not found")

    latest_period = (
        db.query(func.max(TradeObservation.period))
        .filter(TradeObservation.reporter_iso2 == code, TradeObservation.flow == "IMPORT", TradeObservation.is_active.is_(True))
        .scalar()
    )
    imports = []
    if latest_period:
        imports = (
            db.query(TradeObservation)
            .filter(
                TradeObservation.reporter_iso2 == code,
                TradeObservation.flow == "IMPORT",
                TradeObservation.period == latest_period,
                TradeObservation.is_active.is_(True),
            )
            .order_by(TradeObservation.trade_value_usd.desc())
            .all()
        )
    hs_map = {h.code: h for h in db.query(HSCode).filter(HSCode.code.in_([i.hs_code for i in imports])).all()} if imports else {}
    top_products = [
        {
            "hs_code": i.hs_code,
            "title": hs_map[i.hs_code].title if i.hs_code in hs_map else i.hs_code,
            "sector": hs_map[i.hs_code].sector if i.hs_code in hs_map else "",
            "trade_value_usd": i.trade_value_usd,
            "yoy_growth_pct": i.yoy_growth_pct,
            "unit_value_usd": round(i.trade_value_usd / i.quantity, 2) if i.quantity > 0 else None,
            "period": i.period,
        }
        for i in imports[:10]
    ]

    tariffs = (
        db.query(TariffRate)
        .filter(TariffRate.importer_iso2 == code, TariffRate.is_active.is_(True))
        .all()
    )
    ag_all = db.query(TradeAgreement).all()
    ag_map = {a.id: a for a in ag_all}
    partner_agreements = [
        {
            "id": a.id,
            "name": a.name,
            "exporter_iso2": a.exporter_iso2,
            "status": a.status,
            "effective_date": a.effective_date,
            "summary": a.summary,
        }
        for a in ag_all
        if code in (a.partner_iso2_list or []) or a.exporter_iso2 == code
    ]

    # Top trade partners (exporters in DB for top products)
    exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.flow == "EXPORT",
            TradeObservation.is_active.is_(True),
            TradeObservation.hs_code.in_([i.hs_code for i in imports[:3]]) if imports else True,
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .limit(8)
        .all()
    )
    all_countries = {x.iso2: x for x in db.query(Country).all()}
    trade_partners = []
    seen_p: set[str] = set()
    for e in exports:
        if e.reporter_iso2 == code or e.reporter_iso2 in seen_p:
            continue
        seen_p.add(e.reporter_iso2)
        pc = all_countries.get(e.reporter_iso2)
        trade_partners.append(
            {
                "iso2": e.reporter_iso2,
                "name": pc.name if pc else e.reporter_iso2,
                "flag_emoji": pc.flag_emoji if pc else "",
                "export_value_usd": e.trade_value_usd,
                "hs_code": e.hs_code,
            }
        )

    notes = db.query(CountryNote).filter(CountryNote.country_iso2 == code).all()
    risks = [
        {"id": n.id, "severity": n.severity, "title": n.title, "summary": n.summary, "source": n.source, "published_at": n.published_at}
        for n in notes if n.kind in {"risk", "regulation"}
    ]
    news = [
        {"id": n.id, "severity": n.severity, "title": n.title, "summary": n.summary, "source": n.source, "published_at": n.published_at}
        for n in notes if n.kind == "news"
    ]

    return {
        "country": CountrySummary(
            iso2=c.iso2, iso3=c.iso3, name=c.name, flag_emoji=c.flag_emoji,
            region=c.region, subregion=c.subregion, income_level=c.income_level,
            capital_city=c.capital_city, latitude=c.latitude, longitude=c.longitude,
            currency=c.currency, fx_to_usd=c.fx_to_usd, standard_vat_pct=c.standard_vat_pct,
            applied_tariff_mean_pct=c.applied_tariff_mean_pct, import_gdp_pct=c.import_gdp_pct,
            is_reexport_hub=c.is_reexport_hub,
            customs_disclosure_policy=c.customs_disclosure_policy,
            ease_of_entry_score=c.ease_of_entry_score, field_sources=c.field_sources,
        ),
        "total_imports_usd": sum(i.trade_value_usd for i in imports),
        "period": latest_period,
        "top_products": top_products,
        "tariffs": [
            {
                "hs_code": t.hs_code,
                "exporter_iso2": t.exporter_iso2,
                "mfn_duty_pct": t.mfn_duty_pct,
                "preferential_duty_pct": t.preferential_duty_pct,
                "agreement_name": ag_map[t.agreement_id].name if t.agreement_id in ag_map else None,
                "eligibility_status": t.eligibility_status,
                "quota_note": t.quota_note,
            }
            for t in tariffs
        ],
        "agreements": partner_agreements,
        "trade_partners": trade_partners,
        "risks": risks,
        "news": news,
    }


@router.get("/regions", tags=["Reference"])
def list_regions(db: Session = Depends(get_db)):
    countries = db.query(Country).all()
    by_reg: dict[str, list[Country]] = {}
    for c in countries:
        by_reg.setdefault(c.region, []).append(c)
    return [
        {
            "id": reg.lower().replace(" ", "-").replace("&", "and"),
            "name": reg,
            "country_count": len(c_list),
            "avg_tariff_pct": round(sum(c.applied_tariff_mean_pct for c in c_list) / len(c_list), 2),
        }
        for reg, c_list in sorted(by_reg.items())
    ]


@router.get("/regions/{region_id}", tags=["Reference"])
def get_region_profile(region_id: str, db: Session = Depends(get_db)):
    slug = region_id.lower()
    countries = db.query(Country).all()
    matched = [
        c for c in countries
        if c.region.lower().replace(" ", "-").replace("&", "and") == slug or c.region.lower() == slug
    ]
    if not matched:
        raise HTTPException(status_code=404, detail=f"Region '{region_id}' not found")

    region_name = matched[0].region
    iso_set = {c.iso2 for c in matched}
    latest_period = db.query(func.max(TradeObservation.period)).filter(TradeObservation.is_active.is_(True)).scalar()
    obs = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.reporter_iso2.in_(iso_set),
            TradeObservation.flow == "IMPORT",
            TradeObservation.period == latest_period,
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .all()
        if latest_period
        else []
    )
    by_hs: dict[str, float] = {}
    for o in obs:
        by_hs[o.hs_code] = by_hs.get(o.hs_code, 0.0) + o.trade_value_usd
    hs_map = {h.code: h for h in db.query(HSCode).filter(HSCode.code.in_(list(by_hs.keys()))).all()} if by_hs else {}

    ag_all = db.query(TradeAgreement).all()
    ags = [
        {
            "id": a.id,
            "name": a.name,
            "status": a.status,
            "effective_date": a.effective_date,
            "summary": a.summary,
        }
        for a in ag_all
        if iso_set.intersection(set(a.partner_iso2_list or []))
    ]
    return {
        "region_id": region_id,
        "name": region_name,
        "country_count": len(matched),
        "total_imports_usd": sum(o.trade_value_usd for o in obs),
        "period": latest_period,
        "countries": [
            {
                "iso2": c.iso2,
                "name": c.name,
                "flag_emoji": c.flag_emoji,
                "currency": c.currency,
                "applied_tariff_mean_pct": c.applied_tariff_mean_pct,
                "ease_of_entry_score": c.ease_of_entry_score,
            }
            for c in sorted(matched, key=lambda x: x.name)
        ],
        "top_products": [
            {
                "hs_code": code,
                "title": hs_map[code].title if code in hs_map else code,
                "trade_value_usd": val,
            }
            for code, val in sorted(by_hs.items(), key=lambda kv: kv[1], reverse=True)[:10]
        ],
        "agreements": ags,
    }


@router.get("/products", response_model=ProductsPaginatedResponse, tags=["Products"])
@router.get("/products/search", response_model=ProductsPaginatedResponse, tags=["Products"])
def list_products(
    search: str = Query(default="", description="Search HS code, title, or chapter"),
    q: str = Query(default="", description="Alias for search"),
    chapter: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=100, ge=1, le=10000),
    db: Session = Depends(get_db),
):
    term_raw = (search or q).strip()
    query = db.query(HSCode)
    if term_raw:
        term = f"%{term_raw}%"
        query = query.filter(
            (HSCode.code.ilike(term))
            | (HSCode.title.ilike(term))
            | (HSCode.sector.ilike(term))
            | (HSCode.chapter_title.ilike(term))
        )
    if chapter.strip():
        query = query.filter(HSCode.chapter == chapter.strip().zfill(2))

    # Order active trade-observed HS codes first, then numerically by code
    active_codes = {
        r[0] for r in db.query(TradeObservation.hs_code).filter(TradeObservation.is_active.is_(True)).distinct().all()
    }
    total = query.count()
    total_pages = max(1, math.ceil(total / pageSize))
    safe_page = min(page, total_pages)
    rows = query.order_by(HSCode.code.asc()).offset((safe_page - 1) * pageSize).limit(pageSize).all()
    # Prioritize active codes at the top of page 1 when unfiltered
    if safe_page == 1 and not term_raw and not chapter.strip():
        rows = sorted(rows, key=lambda h: (0 if h.code in active_codes else 1, h.code))

    chap_rows = (
        db.query(HSCode.chapter, HSCode.chapter_title, func.count(HSCode.code))
        .group_by(HSCode.chapter, HSCode.chapter_title)
        .order_by(HSCode.chapter.asc())
        .all()
    )
    chapters = [
        {"chapter": ch, "title": ch_t or f"Chapter {ch}", "count": cnt}
        for ch, ch_t, cnt in chap_rows
    ]

    return ProductsPaginatedResponse(
        items=[
            HSCodeSummary(
                code=h.code, revision=h.revision, chapter=h.chapter, chapter_title=h.chapter_title,
                heading=h.heading, title=h.title, sector=h.sector, default_unit=h.default_unit,
                cbam_covered=h.cbam_covered,
                cbam_default_intensity_tco2_per_ton=h.cbam_default_intensity_tco2_per_ton,
                india_export_strength_score=h.india_export_strength_score,
            )
            for h in rows
        ],
        page=safe_page,
        pageSize=pageSize,
        total=total,
        totalPages=total_pages,
        chapters=chapters,
    )


@router.get("/roles", response_model=list[RoleSummary], tags=["Reference"])
def list_roles(db: Session = Depends(get_db)):
    rows = db.query(PlatformRole).order_by(PlatformRole.label.asc()).all()
    return [
        RoleSummary(id=r.id, label=r.label, perspective_code=r.perspective_code, description=r.description)
        for r in rows
    ]


@router.get("/organizations", response_model=list[OrganizationSummary], tags=["Reference"])
def list_organizations(db: Session = Depends(get_db)):
    c_map = {c.iso2: c.flag_emoji for c in db.query(Country).all()}
    orgs = db.query(Company).order_by(Company.name.asc()).all()
    res = [
        OrganizationSummary(
            id=o.id,
            name=o.name,
            country_iso2=o.country_iso2,
            flag_emoji=c_map.get(o.country_iso2, ""),
            role=o.role,
            verification_status=o.verification_status,
            default_hs_code=o.default_hs_code or (o.hs_codes[0] if o.hs_codes else "850152"),
            default_destination_iso2=o.default_destination_iso2 or "US",
            hs_portfolio=o.hs_codes or ["850152"],
        )
        for o in orgs
    ]
    res.append(
        OrganizationSummary(
            id="platform_admin",
            name="Platform Admin",
            country_iso2="IN",
            flag_emoji=c_map.get("IN", ""),
            role="admin",
            verification_status="verified_kyb",
            default_hs_code="850152",
            default_destination_iso2="US",
            hs_portfolio=["850152", "850440", "720851"],
        )
    )
    return res


@router.get("/reference/metadata", tags=["Reference"])
def get_reference_metadata(
    hs_code: str | None = Query(default=None),
    origin: str = Query(default="IN"),
    org_id: str | None = Query(default=None),
    perspective: str = Query(default="exporter"),
    db: Session = Depends(get_db),
):
    """Provide non-hardcoded UI dropdown choices from backend definitions & live DB."""
    return {
        "incoterms": [
            {"code": "EXW", "label": "EXW — Ex Works"},
            {"code": "FCA", "label": "FCA — Free Carrier"},
            {"code": "FOB", "label": "FOB — Free On Board"},
            {"code": "CFR", "label": "CFR — Cost and Freight"},
            {"code": "CIF", "label": "CIF — Cost, Insurance & Freight"},
            {"code": "DAP", "label": "DAP — Delivered at Place"},
            {"code": "DDP", "label": "DDP — Delivered Duty Paid"},
        ],
        "freight_modes": [
            {"code": "SEA_FCL", "label": "Sea FCL (Full Container)"},
            {"code": "SEA_LCL", "label": "Sea LCL (Consolidated)"},
            {"code": "AIR", "label": "Air Freight"},
        ],
        "payment_methods": [
            {"code": "LC", "label": "Irrevocable L/C"},
            {"code": "TT_ADVANCE", "label": "T/T Advance"},
            {"code": "CAD", "label": "Cash Against Documents"},
            {"code": "OPEN_ACCOUNT", "label": "Open Account"},
        ],
        "marketplace_categories": [
            {"id": "physical_goods", "label": "Physical goods"},
            {"id": "digital_exports", "label": "Digital exports"},
            {"id": "services", "label": "Services"},
            {"id": "other", "label": "Other"},
        ],
        "report_tabs": [
            {"id": "overview", "label": "Overview"},
            {"id": "markets", "label": "Markets & Heatmaps"},
            {"id": "competitors", "label": "Competitors"},
            {"id": "tariffs", "label": "Tariffs & FTA"},
            {"id": "landed_cost", "label": "Landed cost"},
            {"id": "marketplace", "label": "Marketplace"},
            {"id": "orders", "label": "Orders"},
        ],
        "accent_options": [
            {"id": "teal", "label": "Ocean Teal", "hex": "#0F766E"},
            {"id": "indigo", "label": "Maritime Indigo", "hex": "#375A9E"},
            {"id": "emerald", "label": "Harbor Emerald", "hex": "#217A5A"},
            {"id": "amber", "label": "Saffron Amber", "hex": "#B86E18"},
            {"id": "slate", "label": "Trade Slate", "hex": "#334E68"},
        ],
        "advisor_prompts": get_advisor_suggested_prompts(
            db,
            hs_code=hs_code,
            origin_country=origin,
            org_id=org_id,
            perspective=perspective,
        ),
    }


@router.get("/products/{hs_code}/intelligence", response_model=ProductIntelligenceResponse, tags=["Products"])
def get_product_intelligence(hs_code: str, db: Session = Depends(get_db)):
    hs = db.query(HSCode).filter(HSCode.code == hs_code).first()
    if not hs:
        raise HTTPException(status_code=404, detail=f"HS code {hs_code} not found")

    country_map = {c.iso2: c for c in db.query(Country).all()}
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
        tot_qty = sum(r.quantity if r.quantity > 0 else r.net_weight_kg for r in rows)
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

    latest_period = max(by_period.keys(), default=None)
    latest_imports = by_period.get(latest_period, []) if latest_period else []
    global_import_val = sum(r.trade_value_usd for r in latest_imports)
    global_qty = sum(r.quantity if r.quantity > 0 else r.net_weight_kg for r in latest_imports)
    avg_global_uv = round(global_import_val / global_qty, 2) if global_qty > 0 else 0.0

    exports = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == hs_code,
            TradeObservation.flow == "EXPORT",
            TradeObservation.period == (latest_period or "2023"),
            TradeObservation.is_active.is_(True),
        )
        .order_by(TradeObservation.trade_value_usd.desc())
        .all()
    )
    tot_export_val = sum(e.trade_value_usd for e in exports) or 1.0
    competitors = [
        CompetitorExporterRow(
            exporter_iso2=e.reporter_iso2,
            exporter_name=country_map[e.reporter_iso2].name if e.reporter_iso2 in country_map else e.reporter_iso2,
            flag_emoji=country_map[e.reporter_iso2].flag_emoji if e.reporter_iso2 in country_map else "",
            export_value_usd=e.trade_value_usd,
            avg_export_unit_value_usd=round(e.trade_value_usd / (e.quantity if e.quantity > 0 else e.net_weight_kg), 2)
            if (e.quantity > 0 or e.net_weight_kg > 0)
            else 0.0,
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
@router.get("/products/by-code/{code}", response_model=HSCodeSummary, tags=["Products"])
def get_hs_code(code: str, db: Session = Depends(get_db)):
    h = db.query(HSCode).filter(HSCode.code == code).first()
    if not h:
        raise HTTPException(status_code=404, detail=f"HS code {code} not found")
    return HSCodeSummary(
        code=h.code, revision=h.revision, chapter=h.chapter, chapter_title=h.chapter_title,
        heading=h.heading, title=h.title, sector=h.sector, default_unit=h.default_unit,
        cbam_covered=h.cbam_covered,
        cbam_default_intensity_tco2_per_ton=h.cbam_default_intensity_tco2_per_ton,
        india_export_strength_score=h.india_export_strength_score,
    )


@router.get("/trade/flows", response_model=list[TradeFlowRecord], tags=["Global Trade"])
def get_trade_flows(
    hs_code: str = Query(default="850152"),
    reporter: str | None = Query(default=None),
    flow: str = Query(default="IMPORT"),
    period: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    target_period = period or db.query(func.max(TradeObservation.period)).filter(
        TradeObservation.hs_code == hs_code, TradeObservation.is_active.is_(True)
    ).scalar() or "2023"
    q = db.query(TradeObservation).filter(
        TradeObservation.hs_code == hs_code,
        TradeObservation.flow == flow.upper(),
        TradeObservation.period == target_period,
        TradeObservation.is_active.is_(True),
    )
    if reporter:
        q = q.filter(TradeObservation.reporter_iso2 == reporter.upper())
    obs_list = q.order_by(TradeObservation.trade_value_usd.desc()).all()

    country_map = {c.iso2: c for c in db.query(Country).all()}
    result: list[TradeFlowRecord] = []
    for o in obs_list:
        c = country_map.get(o.reporter_iso2)
        denom = o.quantity if o.quantity > 0 else o.net_weight_kg
        unit_val = round(o.trade_value_usd / denom, 2) if denom > 0 else None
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


_origin_fetch_inflight: set[tuple[str, str]] = set()
_origin_fetch_lock = __import__("threading").Lock()
_origin_fetch_gate = __import__("threading").Semaphore(1)  # Comtrade's keyless preview allows ~1 call / 3 s in total
MAX_QUEUED_ORIGIN_FETCHES = 6


def _origin_fetch_worker(origin: str, hs_code: str, period: str, dests: list[str]) -> None:
    import asyncio

    from app.db.database import SessionLocal
    from app.services.external_data import ensure_bilateral_flows

    db = SessionLocal()
    try:
        with _origin_fetch_gate:  # one fetch job at a time process-wide, others wait their turn
            asyncio.run(ensure_bilateral_flows(db, origin, hs_code, period, dests))
    except Exception:
        import logging

        logging.getLogger("tradebridge.fetch").exception("origin flow prefetch failed (%s %s)", origin, hs_code)
    finally:
        db.close()
        with _origin_fetch_lock:
            _origin_fetch_inflight.discard((origin, hs_code))


def _prefetch_origin_flows(db: Session, req: OpportunitySearchRequest) -> dict:
    """Start (once) a background fill of origin->destination flows; never blocks the search."""
    import threading

    from app.db.models import BilateralTradeFlow, TradeObservation

    if not settings.enable_live_external_fetch:
        return {"state": "disabled"}
    origin = req.origin_country.upper()
    period = (
        db.query(func.max(TradeObservation.period))
        .filter(TradeObservation.hs_code == req.hs_code, TradeObservation.flow == "IMPORT", TradeObservation.is_active.is_(True))
        .scalar()
    )
    if not period:
        return {"state": "no_data"}
    dests = [
        r[0]
        for r in db.query(TradeObservation.reporter_iso2).filter(
            TradeObservation.hs_code == req.hs_code, TradeObservation.flow == "IMPORT",
            TradeObservation.period == period, TradeObservation.is_active.is_(True),
        )
        if r[0] != origin
    ]
    have = {
        r[0]
        for r in db.query(BilateralTradeFlow.reporter_iso2).filter(
            BilateralTradeFlow.partner_iso2 == origin, BilateralTradeFlow.hs_code == req.hs_code,
            BilateralTradeFlow.period == period, BilateralTradeFlow.is_active.is_(True),
        )
    }
    if db.query(BilateralTradeFlow.id).filter(
        BilateralTradeFlow.source_id == "CEPII_BACI", BilateralTradeFlow.period == period
    ).first():
        # Full bilateral coverage is loaded; a market without a row traded under the BACI threshold.
        return {"state": "complete", "have": len(have), "total": len(dests)}
    missing = [d for d in dests if d not in have]
    if not missing:
        return {"state": "complete", "have": len(have), "total": len(dests)}
    key = (origin, req.hs_code)
    with _origin_fetch_lock:
        if key not in _origin_fetch_inflight:
            if len(_origin_fetch_inflight) >= MAX_QUEUED_ORIGIN_FETCHES:
                return {"state": "busy", "have": len(have), "total": len(dests)}
            _origin_fetch_inflight.add(key)
            threading.Thread(target=_origin_fetch_worker, args=(origin, req.hs_code, period, missing), daemon=True).start()
    return {"state": "loading", "have": len(have), "total": len(dests)}


@router.post("/opportunities/search", response_model=OpportunitySearchResponse, tags=["Opportunities"])
def search_opportunities(req: OpportunitySearchRequest, db: Session = Depends(get_db)):
    import json

    req_hash = hashlib.sha256(json.dumps(req.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()[:16]
    cache_key = f"opp:{req.hs_code}:{req.origin_country.upper()}:{req_hash}"
    cached = cache_service.get_json(cache_key)
    if cached is not None:
        return OpportunitySearchResponse(**cached)
    coverage = _prefetch_origin_flows(db, req)
    res = find_export_opportunities(db, req)
    res.summary["origin_data_state"] = coverage.get("state")
    if coverage.get("state") == "loading":
        res.summary["origin_data_note"] = (
            f"Loading your existing sales into each market from UN Comtrade ({coverage['have']} of {coverage['total']} done). "
            "Rankings will update automatically."
        )
    cache_service.set_json(cache_key, res.model_dump(mode="json"), ttl_seconds=5 if coverage.get("state") == "loading" else 120)
    return res


@router.get("/opportunities/verdict", tags=["Opportunities"])
def get_country_opportunity_verdict(
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    destination: str = Query(default="US"),
    perspective: FinancialPerspective = Query(default="exporter"),
    db: Session = Depends(get_db),
):
    """Return a rich Sell-to-Country verdict & step-by-step playbook for ANY origin -> destination."""
    origin_u = origin.upper()
    dest_u = destination.upper()
    res = find_export_opportunities(
        db,
        OpportunitySearchRequest(
            origin_country=origin_u,
            hs_code=hs_code,
            target_markets=[dest_u],
            perspective=perspective,
            page=1,
            pageSize=5,
        ),
    )
    if res.items:
        item = res.items[0]
        return {
            "has_comtrade_flow": True,
            "market": item,
            "verdict": item.verdict,
        }

    # Fallback directly from Country + Tariff metadata when no Comtrade flow ingested yet for destination
    dest_c = db.query(Country).filter(Country.iso2 == dest_u).first()
    if not dest_c:
        raise HTTPException(status_code=404, detail=f"Destination country {dest_u} not found")
    lc = calculate_landed_cost(
        db,
        LandedCostRequest(
            origin_country=origin_u,
            destination_country=dest_u,
            hs_code=hs_code,
            quantity=1000,
            unit_factory_cost_usd=120.0,
            unit_weight_kg=15.0,
            incoterm="CIF",
            perspective=perspective,
        ),
    )
    mfn, eff, ag_name, ag_status, *_ = resolve_effective_tariff_with_meta(
        db, origin_u, dest_u, hs_code, True
    )
    score_est = round(max(25.0, min(88.0, (dest_c.ease_of_entry_score * 0.65) + max(0.0, 25.0 - eff * 2.0))), 1)
    verdict_label = "Strong" if (score_est >= 68 and eff <= 6) else ("Watch" if score_est >= 48 else "Avoid")
    return {
        "has_comtrade_flow": False,
        "country": {
            "iso2": dest_c.iso2,
            "name": dest_c.name,
            "flag_emoji": dest_c.flag_emoji,
            "region": dest_c.region,
            "currency": dest_c.currency,
            "applied_tariff_mean_pct": dest_c.applied_tariff_mean_pct,
            "standard_vat_pct": dest_c.standard_vat_pct,
            "ease_of_entry_score": dest_c.ease_of_entry_score,
        },
        "landed_cost_preview": lc,
        "verdict": {
            "verdict": verdict_label,
            "headline": f"{verdict_label} entry profile for HS {hs_code} into {dest_c.name} (awaiting Comtrade refresh)",
            "reasons": [
                f"Applied tariff duty is {eff}% ({ag_name or 'WDI MFN mean tariff'}).",
                f"Ease of entry score: {dest_c.ease_of_entry_score}/100 · Standard VAT/GST: {dest_c.standard_vat_pct}%.",
                "Click 'Fetch Live UN Comtrade' to pull real bilateral volume and growth figures.",
            ],
            "best_incoterm": "CIF" if eff <= 8 else "FOB",
            "required_documents": [
                "Commercial Invoice",
                "Packing List",
                "Certificate of Origin",
                "Bill of Lading / Air Waybill",
            ],
            "top_competitors": [],
            "buyer_segments": [f"{dest_c.name} Industrial Wholesalers", f"{dest_c.region} Regional Importers"],
            "step_by_step_guide": [
                f"1. Fetch live UN Comtrade & WDI data for HS {hs_code} in {dest_c.name}.",
                f"2. Quote FOB/CIF targeting {eff}% effective duty and {dest_c.standard_vat_pct}% VAT clearance.",
                "3. Verify counterparty KYB & request Irrevocable L/C at sight.",
            ],
        },
    }


@router.get("/perspectives/{perspective}/brief", response_model=PerspectiveBriefResponse, tags=["Opportunities"])
def get_perspective_brief(
    perspective: FinancialPerspective,
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    destination: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return build_perspective_brief(db, perspective, hs_code, origin, destination)


@router.get("/reports/saved", tags=["Reports"])
def list_saved_reports(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rows = db.query(SavedReport).order_by(SavedReport.created_at.desc()).all()
    if actor.role != "admin":
        # shared reports are reachable through their share link only; they are not listed to other tenants
        rows = [r for r in rows if r.tenant_id == actor.org_id]
    return [
        {
            "id": r.id,
            "tenant_id": r.tenant_id,
            "name": r.name,
            "description": r.description,
            "config_json": r.config_json,
            "share_token": r.share_token,
            "is_shared": r.is_shared,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/reports/saved", tags=["Reports"])
def create_saved_report(
    req: SavedReportCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rep = SavedReport(
        id=f"rep_{uuid.uuid4().hex[:8]}",
        tenant_id=actor.org_id,
        name=req.name,
        description=req.description,
        config_json=req.config_json,
        share_token=secrets.token_urlsafe(8),
        is_shared=req.is_shared,
    )
    db.add(rep)
    write_audit_log(db, actor, "SAVE_REPORT_DASHBOARD", "saved_report", rep.id, {"name": rep.name})
    db.commit()
    return {
        "id": rep.id,
        "name": rep.name,
        "share_token": rep.share_token,
        "config_json": rep.config_json,
    }


@router.put("/reports/saved/{report_id}", tags=["Reports"])
def update_saved_report(
    report_id: str,
    req: SavedReportCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rep = db.query(SavedReport).filter(SavedReport.id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Saved report not found")
    assert_org_access(actor, {rep.tenant_id}, "update another organization's saved report")
    rep.name = req.name
    rep.description = req.description
    rep.config_json = req.config_json
    rep.is_shared = req.is_shared
    write_audit_log(db, actor, "UPDATE_REPORT_DASHBOARD", "saved_report", rep.id, {})
    db.commit()
    return {"id": rep.id, "name": rep.name, "share_token": rep.share_token}


@router.delete("/reports/saved/{report_id}", tags=["Reports"])
def delete_saved_report(
    report_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    rep = db.query(SavedReport).filter(SavedReport.id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Saved report not found")
    assert_org_access(actor, {rep.tenant_id}, "delete another organization's saved report")
    db.delete(rep)
    write_audit_log(db, actor, "DELETE_REPORT_DASHBOARD", "saved_report", report_id, {})
    db.commit()
    return {"deleted": report_id}


@router.get("/reports/shared/{share_token}", tags=["Reports"])
def get_shared_report(share_token: str, db: Session = Depends(get_db)):
    rep = db.query(SavedReport).filter(SavedReport.share_token == share_token, SavedReport.is_shared.is_(True)).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Shared report link not found")
    return {
        "id": rep.id,
        "name": rep.name,
        "description": rep.description,
        "config_json": rep.config_json,
        "share_token": rep.share_token,
        "created_at": rep.created_at.isoformat(),
    }


@router.get("/reports/{report_type}", tags=["Reports"])
def get_report(
    report_type: str,
    hs: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    destination: str = Query(default=""),
    from_year: str = Query(default="2020", alias="from"),
    to_year: str = Query(default="2026", alias="to"),
    currency: str = Query(default="USD"),
    db: Session = Depends(get_db),
):
    cache_key = f"rep:{report_type}:{hs}:{origin.upper()}:{destination.upper()}:{from_year}:{to_year}:{currency.upper()}"
    cached = cache_service.get_json(cache_key)
    if cached is not None:
        return cached
    data = build_report(db, report_type, hs, origin, from_year, to_year, currency, destination=destination)
    cache_service.set_json(cache_key, data, ttl_seconds=180)
    return data


@router.post("/landed-cost", response_model=LandedCostResponse, tags=["Financials"])
@router.post("/landed-cost/calculate", response_model=LandedCostResponse, tags=["Financials"])
def compute_landed_cost(req: LandedCostRequest, db: Session = Depends(get_db)):
    db.info["allow_live_lane_lookup"] = True  # one lane: fetch its preferential rate from WITS if not cached yet
    return calculate_landed_cost(db, req)


@router.post("/landed-cost/scenarios", tags=["Financials"])
def compare_landed_cost_scenarios(req: LandedCostRequest, db: Session = Depends(get_db)):
    """Compare EXW / FOB / CIF / DDP side-by-side plus multi-destination comparison for active HS."""
    incoterms_to_compare: list[str] = ["EXW", "FOB", "CIF", "DDP"]
    incoterm_scenarios = []
    for term in incoterms_to_compare:
        sub_req = req.model_copy(update={"incoterm": term})
        res = calculate_landed_cost(db, sub_req)
        incoterm_scenarios.append(
            {
                "incoterm": term,
                "quoted_total_usd": res.quoted_price_total_usd,
                "quoted_per_unit_usd": res.quoted_price_per_unit_usd,
                "landed_total_usd": res.total_landed_cost_usd,
                "landed_per_unit_usd": res.landed_cost_per_unit_usd,
                "duty_usd": round(res.total_landed_cost_usd - (req.quantity * req.unit_factory_cost_usd), 2),
                "recoverable_vat_usd": res.recoverable_vat_total_usd,
            }
        )

    dest_candidates = ["US", "GB", "DE", "AE", "JP", "AU"]
    if req.destination_country.upper() not in dest_candidates:
        dest_candidates = [req.destination_country.upper()] + dest_candidates[:5]
    country_map = {c.iso2: c for c in db.query(Country).all()}
    dest_comparison = []
    for iso in dest_candidates:
        if iso == req.origin_country.upper():
            continue
        sub_req = req.model_copy(update={"destination_country": iso})
        res = calculate_landed_cost(db, sub_req)
        c_obj = country_map.get(iso)
        dest_comparison.append(
            {
                "iso2": iso,
                "name": c_obj.name if c_obj else iso,
                "flag": c_obj.flag_emoji if c_obj else "",
                "landed_total_usd": res.total_landed_cost_usd,
                "landed_per_unit_usd": res.landed_cost_per_unit_usd,
                "duty_pct": res.applicable_duty_pct,
                "recoverable_vat_usd": res.recoverable_vat_total_usd,
                "spread_pct": res.estimated_gross_spread_pct,
                "agreement": res.agreement_used or "MFN",
            }
        )
    dest_comparison.sort(key=lambda d: d["landed_per_unit_usd"])
    return {
        "incoterm_scenarios": incoterm_scenarios,
        "destination_ranking": dest_comparison,
    }


@router.get("/data-sources", tags=["Data Provenance"])
def list_data_sources(db: Session = Depends(get_db)):
    rows = db.query(DataSource).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "source_type": r.source_type,
            "license": r.license,
            "retrieved_at": r.retrieved_at,
            "status": r.status,
        }
        for r in rows
    ]


@router.get("/data-freshness", tags=["Data Provenance"])
def data_freshness(db: Session = Depends(get_db)):
    """Age of every loaded dataset against its refresh interval (report only)."""
    from app.services.data_freshness import freshness

    items = freshness(db)
    return {"items": items, "stale": [i["dataset"] for i in items if i["status"] != "fresh"]}


@router.get("/tariffs/compare", response_model=list[TariffComparisonItem], tags=["FTA & Tariffs"])
def compare_tariffs(
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    apply_preferential_fta: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    cache_key = f"tariff:{hs_code}:{origin.upper()}:{apply_preferential_fta}"
    cached = cache_service.get_json(cache_key)
    if cached is not None:
        return [TariffComparisonItem(**item) for item in cached]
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
        mfn, eff, ag_name, ag_status, elig, d_status, d_source, d_label, d_ret, eff_from = resolve_effective_tariff_with_meta(
            db, origin, t.importer_iso2, hs_code, apply_preferential_fta
        )
        imp = country_map.get(t.importer_iso2)
        ag = ag_map.get(t.agreement_id) if t.agreement_id else None
        is_eu_cbam = bool(hs and hs.cbam_covered and t.importer_iso2 in EU27)
        items.append(
            TariffComparisonItem(
                exporter_iso2=t.exporter_iso2,
                importer_iso2=t.importer_iso2,
                importer_name=imp.name if imp else t.importer_iso2,
                flag_emoji=imp.flag_emoji if imp else "",
                region=imp.region if imp else "",
                hs_code=t.hs_code,
                mfn_duty_pct=mfn,
                preferential_duty_pct=t.preferential_duty_pct,
                effective_duty_pct=eff,
                duty_saving_pct_points=round(max(0.0, mfn - eff), 2),
                agreement_id=t.agreement_id,
                agreement_name=ag.name if ag else ag_name,
                agreement_status=ag.status if ag else ag_status,
                effective_from=eff_from,
                eligibility_status=elig,
                rule_of_origin=t.rule_of_origin,
                required_certificates=t.required_certificates or [],
                ntm_requirements=t.ntm_requirements or [],
                quota_note=t.quota_note,
                cbam_covered=is_eu_cbam,
                data_status=d_status,
                source=d_source,
                source_label=d_label,
                retrieved_at=d_ret,
            )
        )
    # Every other importer: real WITS MFN schedule (+ cached lane preference / known preferential partners).
    from app.db.models import MfnTariff, PreferentialPartner, PreferentialTariff

    curated = {i.importer_iso2 for i in items}
    origin_u = origin.upper()
    pref_lane = {
        r.importer_iso2: r
        for r in db.query(PreferentialTariff).filter(
            PreferentialTariff.exporter_iso2 == origin_u, PreferentialTariff.hs_code == hs_code)
    }
    pref_partner = {
        r.importer_iso2: r
        for r in db.query(PreferentialPartner).filter(PreferentialPartner.partner_iso2 == origin_u)
    }
    for m in db.query(MfnTariff).filter(MfnTariff.hs_code == hs_code):
        if m.importer_iso2 in curated or m.importer_iso2 == origin_u:
            continue
        imp = country_map.get(m.importer_iso2)
        eff, pref_pct, ag_name, ag_status, elig = m.avg_pct, None, None, None, "mfn_applied_hs6_average"
        lane = pref_lane.get(m.importer_iso2)
        if apply_preferential_fta and lane and lane.tariff_type == "PREF" and lane.avg_pct is not None and lane.avg_pct < m.avg_pct:
            eff = pref_pct = lane.avg_pct
            ag_name, ag_status, elig = "Preferential scheme (WITS/TRAINS lane data)", "in_force", "verify_origin_rule"
        elif m.importer_iso2 in pref_partner:
            pp = pref_partner[m.importer_iso2]
            ag_name = f"{imp.name if imp else m.importer_iso2} grants preferences to {origin_u} ({pp.sample_products_with_preference}/{pp.sample_size} sampled lines); check this product's rate"
            elig = "verify_origin_rule"
        items.append(
            TariffComparisonItem(
                exporter_iso2=origin_u, importer_iso2=m.importer_iso2,
                importer_name=imp.name if imp else m.importer_iso2, flag_emoji=imp.flag_emoji if imp else "",
                region=imp.region if imp else "", hs_code=hs_code,
                mfn_duty_pct=round(m.avg_pct, 2), preferential_duty_pct=pref_pct, effective_duty_pct=round(eff, 2),
                duty_saving_pct_points=round(max(0.0, m.avg_pct - eff), 2),
                agreement_id=None, agreement_name=ag_name, agreement_status=ag_status, effective_from=str(m.year),
                eligibility_status=elig, rule_of_origin="", required_certificates=[], ntm_requirements=[],
                quota_note="Tariff-rate quotas and specific duties are not reflected in the HS6 average",
                cbam_covered=bool(hs and hs.cbam_covered and m.importer_iso2 in EU27),
                data_status="official", source=m.source_id,
                source_label=f"World Bank WITS/TRAINS applied tariff, HS6 simple average ({m.year}); range {m.min_pct}-{m.max_pct}%",
                retrieved_at=m.retrieved_at,
            )
        )
    items.sort(key=lambda i: (i.effective_duty_pct, i.importer_name))
    cache_service.set_json(cache_key, [i.model_dump(mode="json") for i in items], ttl_seconds=180)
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


@router.get("/marketplace/facets", tags=["Marketplace"])
def get_marketplace_facets(db: Session = Depends(get_db)):
    rows = db.query(MarketplaceListing).filter(MarketplaceListing.status == "active").all()
    cat_counts: dict[str, int] = {"physical_goods": 0, "digital_exports": 0, "services": 0, "other": 0}
    sub_counts: dict[str, int] = {}
    type_counts: dict[str, int] = {"offer": 0, "demand": 0}
    country_counts: dict[str, int] = {}
    for r in rows:
        cat_counts[r.category] = cat_counts.get(r.category, 0) + 1
        sub_counts[r.subcategory] = sub_counts.get(r.subcategory, 0) + 1
        type_counts[r.listing_type] = type_counts.get(r.listing_type, 0) + 1
        country_counts[r.origin_iso2] = country_counts.get(r.origin_iso2, 0) + 1
    return {
        "total": len(rows),
        "categories": [
            {"id": "physical_goods", "label": "Physical goods", "count": cat_counts["physical_goods"]},
            {"id": "digital_exports", "label": "Digital exports", "count": cat_counts["digital_exports"]},
            {"id": "services", "label": "Services", "count": cat_counts["services"]},
            {"id": "other", "label": "Other", "count": cat_counts["other"]},
        ],
        "types": [{"id": k, "count": v} for k, v in type_counts.items()],
        "subcategories": [{"id": k, "count": v} for k, v in sorted(sub_counts.items())],
        "countries": [{"iso2": k, "count": v} for k, v in sorted(country_counts.items())],
    }


@router.get("/marketplace/listings", tags=["Marketplace"])
def list_marketplace_listings(
    listing_type: str = Query(default="", alias="type"),
    category: str = Query(default=""),
    subcategory: str = Query(default=""),
    country: str = Query(default=""),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=12, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(MarketplaceListing).filter(MarketplaceListing.status == "active")
    if listing_type.strip():
        q = q.filter(MarketplaceListing.listing_type == listing_type.strip().lower())
    if category.strip():
        q = q.filter(MarketplaceListing.category == category.strip().lower())
    if subcategory.strip():
        q = q.filter(MarketplaceListing.subcategory == subcategory.strip().lower())
    if country.strip():
        iso = country.strip().upper()
        q = q.filter(MarketplaceListing.origin_iso2 == iso)
    if search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            (MarketplaceListing.title.ilike(term))
            | (MarketplaceListing.description.ilike(term))
            | (MarketplaceListing.subcategory.ilike(term))
        )

    total = q.count()
    total_pages = max(1, math.ceil(total / pageSize))
    safe_page = min(page, total_pages)
    rows = (
        q.order_by(MarketplaceListing.created_at.desc())
        .offset((safe_page - 1) * pageSize)
        .limit(pageSize)
        .all()
    )
    comp_rows = db.query(Company).all()
    comp_map = {c.id: c.name for c in comp_rows}
    demo_ids = {c.id for c in comp_rows if (c.data_provenance or "").startswith("DEMO")}
    c_map = {c.iso2: c for c in db.query(Country).all()}
    items = [
        MarketplaceListingItem(
            id=r.id,
            company_id=r.company_id,
            company_name=comp_map.get(r.company_id, r.company_id),
            listing_type=r.listing_type,
            category=r.category,
            subcategory=r.subcategory,
            title=r.title,
            description=r.description,
            hs_code=r.hs_code,
            price_usd=r.price_usd,
            currency=r.currency,
            unit=r.unit,
            origin_iso2=r.origin_iso2,
            origin_name=c_map[r.origin_iso2].name if r.origin_iso2 in c_map else r.origin_iso2,
            origin_flag=c_map[r.origin_iso2].flag_emoji if r.origin_iso2 in c_map else "",
            buyer_countries=r.buyer_countries or [],
            certifications=r.certifications or [],
            status=r.status,
            is_demo=r.company_id in demo_ids,
        )
        for r in rows
    ]
    return {
        "items": items,
        "page": safe_page,
        "pageSize": pageSize,
        "total": total,
        "totalPages": total_pages,
    }


@router.post("/marketplace/listings", tags=["Marketplace"])
def create_marketplace_listing(
    req: MarketplaceListingCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    comp = db.query(Company).filter(Company.id == req.company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    assert_org_access(actor, {comp.tenant_id, comp.id}, "create listing for another organization")
    require_verified_org(comp, actor, "publish a marketplace listing")
    listing = MarketplaceListing(
        id=f"lst_{uuid.uuid4().hex[:8]}",
        tenant_id=comp.tenant_id,
        company_id=comp.id,
        listing_type=req.listing_type,
        category=req.category,
        subcategory=req.subcategory.lower(),
        title=req.title,
        description=req.description,
        hs_code=req.hs_code,
        price_usd=req.price_usd,
        currency=req.currency.upper(),
        unit=req.unit,
        origin_iso2=comp.country_iso2,
        buyer_countries=[x.upper() for x in req.buyer_countries],
        certifications=req.certifications,
    )
    db.add(listing)
    write_audit_log(db, actor, "CREATE_LISTING", "marketplace_listing", listing.id, {"category": listing.category})
    db.commit()
    return {"id": listing.id, "status": listing.status}


def _company_profile(c: Company, private: bool) -> CompanyProfile:
    """Tax and registration numbers, contacts, sanctions status and risk score are for the company itself and reviewers only."""
    return CompanyProfile(
        id=c.id, name=c.name, country_iso2=c.country_iso2, role=c.role,
        business_type=c.business_type, hs_codes=c.hs_codes or [],
        certifications=c.certifications or [], verification_status=c.verification_status,
        annual_capacity_units=c.annual_capacity_units, estimated_annual_demand_usd=c.estimated_annual_demand_usd,
        moq_units=c.moq_units, lead_time_days=c.lead_time_days,
        dpdp_consent_verified=c.dpdp_consent_verified, data_provenance=c.data_provenance, last_updated=c.last_updated,
        **({"registry_refs": c.registry_refs or {}, "purchasing_contact": c.purchasing_contact,
            "sanctions_status": c.sanctions_status, "risk_score": c.risk_score} if private else {}),
    )


@router.get("/companies", response_model=list[CompanyProfile], tags=["Buyer & Seller"])
def list_companies(
    role: str | None = Query(default=None),
    hs_code: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: ActorContext | None = Depends(get_optional_actor),
):
    q = db.query(Company)
    if role:
        q = q.filter(Company.role == role.lower())
    rows = q.all()
    if hs_code:
        rows = [c for c in rows if hs_code in (c.hs_codes or [])]
    return [_company_profile(c, private=bool(actor and (actor.role == "admin" or actor.org_id in {c.id, c.tenant_id}))) for c in rows]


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
        verification_status="pending_kyb",  # a typed-in registration number proves nothing; only a reviewer can verify
        registry_refs=reg_refs,
        annual_capacity_units=req.annual_capacity_units,
        moq_units=req.moq_units,
        lead_time_days=req.lead_time_days,
        risk_score=35.0,
        dpdp_consent_verified=req.dpdp_consent_verified,
        data_provenance="OPTED_IN_SELF_REGISTRATION",
        last_updated=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(comp)
    write_audit_log(db, actor, "REGISTER_COMPANY", "company", comp.id, {"role": comp.role})
    db.commit()
    db.refresh(comp)
    return _company_profile(comp, private=True)  # the caller's own input


KYB_DOC_CATEGORIES = ("kyb_registration", "kyb_tax_id", "kyb_address_proof", "kyb_director_id", "kyb_other")


def _kyb_snapshot(db: Session, comp: Company) -> dict:
    docs = (db.query(DocumentVault).filter(DocumentVault.resource_type == "company", DocumentVault.resource_id == comp.id,
                                           DocumentVault.doc_category.in_(KYB_DOC_CATEGORIES)).all())
    last = (db.query(AuditLog).filter(AuditLog.resource_type == "company", AuditLog.resource_id == comp.id,
                                      AuditLog.action.in_(("KYB_APPROVED", "KYB_REJECTED", "KYB_REVOKED"))).order_by(AuditLog.created_at.desc()).first())
    from app.services.sanctions_screening import screen_name

    return {
        "company_id": comp.id, "company_name": comp.name, "country_iso2": comp.country_iso2,
        "status": comp.verification_status,
        "valid_until": comp.kyb_valid_until.isoformat() if comp.kyb_valid_until else None,
        "registry_checks": {k: v for k, v in (comp.registry_refs or {}).items() if k in ("lei_check", "vat_check")},
        "expired": kyb_expired(comp),
        "sanctions_hits": screen_name(db, comp.name),
        "screening_active": db.query(SanctionsEntry.id).limit(1).first() is not None,
        "sanctions_note": "Name screening against OFAC SDN and UN Security Council lists. A hit needs a human review; no hit is not a clearance.",
        "documents": [{"id": d.id, "category": d.doc_category, "filename": d.filename, "size_bytes": d.size_bytes,
                       "sha256": d.sha256_hex} for d in docs],
        "required": ["kyb_registration"],
        "last_decision": ({"outcome": last.action, "note": (last.details or {}).get("note", ""),
                           "at": last.created_at.isoformat()} if last else None),
    }


@router.get("/companies/{company_id}/kyb", tags=["Buyer & Seller"])
def get_kyb_status(company_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    assert_org_access(actor, {comp.id}, "view another organization's verification")
    return _kyb_snapshot(db, comp)


@router.post("/companies/{company_id}/kyb/submit", tags=["Buyer & Seller"])
def submit_kyb(company_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    if actor.org_id != comp.id:
        raise HTTPException(status_code=403, detail="Only your own organization can request verification.")
    if comp.verification_status == "verified_kyb" and not kyb_expired(comp):
        raise HTTPException(status_code=409, detail="Your organization is already verified.")
    if comp.verification_status == "kyb_submitted":
        raise HTTPException(status_code=409, detail="Your documents are already with a reviewer.")
    snap = _kyb_snapshot(db, comp)
    if not any(d["category"] == "kyb_registration" for d in snap["documents"]):
        raise HTTPException(status_code=422, detail="Upload your company registration certificate (category kyb_registration) first.")
    comp.verification_status = "kyb_submitted"
    if snap["sanctions_hits"]:
        comp.sanctions_status = "review"  # blocks trading until a reviewer clears it
    write_audit_log(db, actor, "KYB_SUBMITTED", "company", comp.id, {"documents": len(snap["documents"]), "sanctions_hits": len(snap["sanctions_hits"])})
    db.commit()
    return _kyb_snapshot(db, comp)


@router.get("/admin/kyb/queue", tags=["Buyer & Seller"])
def kyb_review_queue(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="Reviewer access only.")
    pending = db.query(Company).filter(Company.verification_status == "kyb_submitted").order_by(Company.name).all()
    return [_kyb_snapshot(db, c) for c in pending]


@router.post("/admin/kyb/{company_id}/decision", tags=["Buyer & Seller"])
def decide_kyb(company_id: str, req: KybDecisionRequest, db: Session = Depends(get_db),
               actor: ActorContext = Depends(get_actor_context)):
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="Reviewer access only.")
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    if comp.verification_status != "kyb_submitted":
        raise HTTPException(status_code=409, detail="This company has no verification request awaiting review.")
    if not req.approve and len(req.note.strip()) < 5:
        raise HTTPException(status_code=422, detail="Say why the request was rejected so the company can fix it.")
    hits = _kyb_snapshot(db, comp)["sanctions_hits"] if req.approve else []
    if hits and len(req.note.strip()) < 10:
        raise HTTPException(status_code=409, detail=f"Possible sanctions match ({hits[0]['listed_name']}, {hits[0]['list']}). "
                                                    "Record in the note why this is a different entity before approving.")
    if req.approve:
        from app.services.restrictions import get_restriction

        restriction = get_restriction(comp.country_iso2)
        if restriction and restriction.level == "embargo":
            raise HTTPException(status_code=422, detail=f"Companies in {comp.country_iso2} cannot be verified: {restriction.summary}")
        comp.verification_status = "verified_kyb"
        comp.sanctions_status = "clear"
        comp.risk_score = min(comp.risk_score, 15.0)
        comp.kyb_valid_until = datetime.now(timezone.utc) + timedelta(days=365)
    else:
        comp.verification_status = "kyb_rejected"
    comp.last_updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    write_audit_log(db, actor, "KYB_APPROVED" if req.approve else "KYB_REJECTED", "company", comp.id, {"note": req.note.strip()})
    notify(db, comp.id, "kyb_decision", "Business verification approved" if req.approve else "Business verification needs changes",
           "You can now transact." if req.approve else req.note.strip(), "/integrations")
    db.commit()
    return _kyb_snapshot(db, comp)


@router.post("/admin/kyb/{company_id}/revoke", tags=["Buyer & Seller"])
def revoke_kyb(company_id: str, req: KybDecisionRequest, db: Session = Depends(get_db),
               actor: ActorContext = Depends(get_actor_context)):
    """Withdraw verification (fraud, sanctions hit, expired documents). The company can no longer transact until re-reviewed."""
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="Reviewer access only.")
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    if comp.verification_status != "verified_kyb":
        raise HTTPException(status_code=409, detail="Only a verified company can be revoked.")
    if len(req.note.strip()) < 5:
        raise HTTPException(status_code=422, detail="A reason is required to revoke verification.")
    comp.verification_status = "kyb_revoked"
    comp.sanctions_status = "review"
    comp.last_updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    write_audit_log(db, actor, "KYB_REVOKED", "company", comp.id, {"note": req.note.strip()})
    notify(db, comp.id, "kyb_decision", "Business verification withdrawn", req.note.strip(), "/integrations")
    db.commit()
    return _kyb_snapshot(db, comp)


@router.post("/companies/{company_id}/verify", tags=["Buyer & Seller"])
def verify_company_kyb(
    company_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Kept for old clients: now only approves a company that submitted documents, with the same checks as the review queue."""
    if actor.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="KYB verification is performed by a TradeBridge reviewer after document review; it cannot be self-approved.",
        )
    snap = decide_kyb(company_id, KybDecisionRequest(approve=True), db, actor)
    return {"company_id": company_id, "verification_status": snap["status"], "sanctions_status": db.query(Company).filter(Company.id == company_id).first().sanctions_status}


def screen_destination(iso2: str) -> dict | None:
    """Embargoed destinations cannot be transacted on the platform; sectoral/targeted regimes return a warning."""
    from app.services.restrictions import get_restriction, load_registry

    r = get_restriction(iso2)
    if not r:
        return None
    if r.level == "embargo":
        raise HTTPException(
            status_code=422,
            detail=f"Trade with {iso2.upper()} is blocked on TradeBridge ({', '.join(r.regimes)}): {r.summary} "
            f"This is a screening aid, not legal advice. Registry reviewed {load_registry().last_reviewed}.",
        )
    return {"level": r.level, "regimes": r.regimes, "summary": r.summary, "sources": r.sources}


def require_owner_for_large_value(db: Session, actor: ActorContext, value_usd: float, what: str) -> None:
    """Four-eyes style control: a regular teammate cannot commit the company to a large deal; the owner (or an admin) must."""
    if actor.role == "admin" or value_usd < settings.owner_approval_usd or actor.auth_method != "jwt_bearer":
        return  # header-based dev/demo actors are not real accounts and have no owner
    if not _is_org_owner(db, actor):
        raise HTTPException(
            status_code=403,
            detail=f"{what} worth ${value_usd:,.0f} needs approval from your organization's owner (limit ${settings.owner_approval_usd:,.0f}).",
        )


def hs_not_found_message(db: Session, code: str) -> str:
    """Explain a rejected HS code, suggesting the current (HS2022) code when it is an old (HS2017) one."""
    from app.db.models import HsConcordance

    current = sorted({r.hs2022 for r in db.query(HsConcordance).filter(HsConcordance.hs2017 == code).all() if r.hs2022 != code})
    if current:
        return (f"HS code '{code}' is from the older HS2017 edition. TradeBridge uses HS2022; the matching code(s): "
                f"{', '.join(current[:6])}.")
    return f"HS code '{code}' is not in the HS6 reference list"


@router.get("/hs/translate", tags=["Reference"])
def translate_hs_code(code: str = Query(..., pattern=r"^\d{6}$"), db: Session = Depends(get_db)):
    """Map between HS2017 and HS2022 six-digit codes (UN Statistics Division correspondence)."""
    from app.db.models import HsConcordance

    rows = db.query(HsConcordance).filter((HsConcordance.hs2017 == code) | (HsConcordance.hs2022 == code)).all()
    return {
        "code": code,
        "as_hs2017": sorted({r.hs2017 for r in rows if r.hs2022 == code}),   # what this HS2022 code was called in 2017
        "as_hs2022": sorted({r.hs2022 for r in rows if r.hs2017 == code}),   # what this HS2017 code is called now
        "in_current_reference_list": db.query(HSCode).filter(HSCode.code == code).first() is not None,
        "source": "UN Statistics Division HS2022 to HS2017 correspondence table",
    }


def assert_no_demo_mix(a: Company | None, b: Company | None) -> None:
    """Fictional demo companies may only trade with each other, never with a real organization."""
    if not a or not b:
        return
    if (a.data_provenance == "DEMO_FICTIONAL") != (b.data_provenance == "DEMO_FICTIONAL"):
        raise HTTPException(
            status_code=422,
            detail="One of these companies is a fictional demo profile. Demo profiles can only trade with each other, not with real organizations.",
        )


def require_supplier_can_trade(supplier: Company | None) -> None:
    """The supplier must be able to trade at the moment an order is placed, not only when it quoted."""
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier company not found")
    if supplier.verification_status != "verified_kyb" or kyb_expired(supplier):
        raise HTTPException(status_code=422, detail="The supplier has not completed (or has let lapse) business verification (KYB).")
    screen_destination(supplier.country_iso2)
    if supplier.sanctions_status not in (None, "clear"):
        raise HTTPException(status_code=422, detail=f"The supplier's sanctions screening status is '{supplier.sanctions_status}'.")


def require_verified_org(company: Company, actor: ActorContext, action: str) -> None:
    """Unverified (pending_kyb) organizations may browse and draft but not transact."""
    if actor.role == "admin":
        return
    if company.verification_status != "verified_kyb":
        raise HTTPException(
            status_code=403,
            detail=f"Complete business verification (KYB) before you {action}. Status: {company.verification_status}.",
        )
    if kyb_expired(company):
        raise HTTPException(status_code=403, detail=f"Cannot {action}: your business verification expired. Renew it under Exports & Integrations.")
    screen_destination(company.country_iso2)  # a party based in an embargoed country cannot transact
    if company.sanctions_status not in (None, "clear"):
        raise HTTPException(status_code=403, detail=f"Cannot {action}: sanctions screening status is '{company.sanctions_status}'.")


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
    require_verified_org(buyer, actor, "publish an RFQ")
    if not db.query(Country).filter(Country.iso2 == req.destination_iso2.upper()).first():
        raise HTTPException(status_code=422, detail=f"Unknown destination country '{req.destination_iso2}'")
    if not db.query(HSCode).filter(HSCode.code == req.hs_code).first():
        raise HTTPException(status_code=422, detail=hs_not_found_message(db, req.hs_code))
    rfq_restriction = screen_destination(req.destination_iso2)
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
    return {"id": rfq.id, "status": rfq.status, "title": rfq.title, "restriction_warning": rfq_restriction}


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
        own_quotes = [q for q in quotes if q.supplier_company_id == actor.org_id]
        if not own_quotes and actor.role == "importer":
            raise HTTPException(
                status_code=403,
                detail="Forbidden (tenant isolation): buyer cannot access another buyer's RFQ quotations.",
            )
        quotes = own_quotes

    companies = {c.id: c.name for c in db.query(Company).all()}
    return [
        {
            "id": q.id,
            "rfq_id": q.rfq_id,
            "supplier_company_id": q.supplier_company_id,
            "supplier_name": companies.get(q.supplier_company_id, q.supplier_company_id),
            "quoted_unit_price_usd": q.quoted_unit_price_usd,
            "valid_until": q.valid_until.isoformat() if q.valid_until else None,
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
    require_verified_org(supplier, actor, "submit a quotation")
    notify(db, rfq.buyer_company_id, "quote_received", f"New quotation on '{rfq.title}'", f"{supplier.name} quoted ${req.quoted_unit_price_usd:,.2f} per unit.", "/?tab=marketplace")
    assert_no_demo_mix(supplier, db.query(Company).filter(Company.id == rfq.buyer_company_id).first())
    if rfq.status != "open":
        raise HTTPException(status_code=409, detail=f"RFQ '{rfq.id}' is {rfq.status} and no longer accepts quotations.")
    if supplier.id == rfq.buyer_company_id:
        raise HTTPException(status_code=422, detail="A company cannot quote on its own RFQ.")
    if db.query(Quotation).filter(Quotation.rfq_id == rfq.id, Quotation.supplier_company_id == supplier.id,
                                   Quotation.status == "submitted").first():
        raise HTTPException(status_code=409, detail="You already have an active quotation on this RFQ; withdraw it first.")
    if req.confidential_floor_price_usd and req.confidential_floor_price_usd > req.quoted_unit_price_usd:
        raise HTTPException(status_code=422, detail="Confidential floor price cannot exceed the quoted unit price.")
    q = Quotation(
        id=f"quote_{uuid.uuid4().hex[:8]}",
        tenant_id=supplier.tenant_id,
        rfq_id=req.rfq_id,
        supplier_company_id=req.supplier_company_id,
        quoted_unit_price_usd=req.quoted_unit_price_usd,
        valid_until=datetime.now(timezone.utc) + timedelta(days=req.valid_days),
        confidential_floor_price_usd=req.confidential_floor_price_usd,
        incoterm=req.incoterm,
        lead_time_days=req.lead_time_days,
        notes=req.notes,
    )
    db.add(q)
    write_audit_log(db, actor, "SUBMIT_QUOTATION", "quotation", q.id, {"rfq_id": rfq.id})
    db.commit()
    return {"id": q.id, "rfq_id": q.rfq_id, "status": q.status}


@router.post("/quotes/{quote_id}/accept", tags=["Buyer & Seller"])
async def accept_quotation_and_issue_po(
    quote_id: str,
    req: QuoteAcceptRequest = QuoteAcceptRequest(),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Award an RFQ quotation, issue a TradeOrder with destination compliance checklist, and dispatch webhook event."""
    quote = db.query(Quotation).filter(Quotation.id == quote_id).first()
    if not quote:
        raise HTTPException(status_code=404, detail="Quotation not found")
    rfq = db.query(RFQ).filter(RFQ.id == quote.rfq_id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="Parent RFQ not found")
    assert_org_access(actor, {rfq.buyer_company_id, rfq.tenant_id}, "accept quotations on another organization's RFQ")
    if rfq.status != "open":
        raise HTTPException(status_code=409, detail=f"RFQ '{rfq.id}' is {rfq.status}; only open RFQs can be awarded.")
    if quote.status not in ("submitted", "pending"):
        raise HTTPException(status_code=409, detail=f"Quotation is {quote.status} and cannot be accepted.")
    if quote.valid_until:
        until = quote.valid_until if quote.valid_until.tzinfo else quote.valid_until.replace(tzinfo=timezone.utc)
        if until < datetime.now(timezone.utc):
            raise HTTPException(status_code=409, detail=f"This quotation expired on {until.date().isoformat()}. Ask the supplier to re-quote.")
    buyer_co = db.query(Company).filter(Company.id == rfq.buyer_company_id).first()
    if buyer_co:
        require_verified_org(buyer_co, actor, "award a quotation")
    screen_destination(rfq.destination_iso2)  # sanctions may have changed since the RFQ was published
    supplier_co = db.query(Company).filter(Company.id == quote.supplier_company_id).first()
    assert_no_demo_mix(buyer_co, supplier_co)
    require_supplier_can_trade(supplier_co)  # it may have been revoked, expired or flagged since it quoted
    require_owner_for_large_value(db, actor, rfq.quantity * quote.quoted_unit_price_usd, "Awarding this quotation")

    other_quotes = db.query(Quotation).filter(Quotation.rfq_id == rfq.id).all()
    for sibling in other_quotes:
        sibling.status = "accepted" if sibling.id == quote.id else "not_selected"
        notify(db, sibling.supplier_company_id, "quote_awarded" if sibling.id == quote.id else "quote_not_selected",
               f"Your quotation on '{rfq.title}' was {'accepted' if sibling.id == quote.id else 'not selected'}", "", "/?tab=orders" if sibling.id == quote.id else "/?tab=marketplace")
    rfq.status = "awarded"

    checklist = {
        "commercial_invoice": "draft",
        "packing_list": "draft",
        "bill_of_lading": "pending",
        "electronic_certificate_of_origin": "pending",
    }
    dest_u = rfq.destination_iso2.upper()
    if dest_u == "US":
        checklist["isf_10_2"] = "pending"
    elif dest_u == "GB":
        checklist["ukca_declaration"] = "pending"
    elif dest_u in {"DE", "FR", "NL", "IT", "ES"}:
        checklist["ce_declaration"] = "pending"

    total_val = round(rfq.quantity * quote.quoted_unit_price_usd, 2)
    order = TradeOrder(
        id=f"po_{uuid.uuid4().hex[:8]}",
        tenant_id=rfq.buyer_company_id,
        rfq_id=rfq.id,
        buyer_company_id=rfq.buyer_company_id,
        supplier_company_id=quote.supplier_company_id,
        hs_code=rfq.hs_code,
        destination_iso2=dest_u,
        quantity=rfq.quantity,
        agreed_unit_price_usd=quote.quoted_unit_price_usd,
        incoterm=quote.incoterm,
        total_contract_value_usd=total_val,
        payment_terms=req.payment_terms,
        documents_checklist=checklist,
        status="po_issued",
        order_month=req.order_month,
    )
    db.add(order)
    write_audit_log(
        db,
        actor,
        "ACCEPT_QUOTE_CREATE_ORDER",
        "trade_order",
        order.id,
        {"rfq_id": rfq.id, "quote_id": quote.id, "value_usd": total_val},
    )
    deliveries = await dispatch_webhook_event(
        db,
        tenant_id=rfq.buyer_company_id,
        event_type="tradebridge.order.created",
        payload={
            "order_id": order.id,
            "rfq_id": rfq.id,
            "quote_id": quote.id,
            "hs_code": order.hs_code,
            "destination_iso2": order.destination_iso2,
            "total_contract_value_usd": total_val,
        },
    )
    db.commit()
    return {
        "order_id": order.id,
        "rfq_id": rfq.id,
        "quote_id": quote.id,
        "status": order.status,
        "total_contract_value_usd": total_val,
        "webhook_deliveries": deliveries,
    }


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
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
    currency: str = Query(default="USD"),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    orders = db.query(TradeOrder).order_by(TradeOrder.created_at.desc()).all()
    if actor.role != "admin":
        orders = [
            o for o in orders if actor.org_id in {o.buyer_company_id, o.supplier_company_id, o.tenant_id}
        ]
    companies = {c.id: c.name for c in db.query(Company).all()}
    fx = get_fx_multiplier(db, currency)

    total = len(orders)
    total_pages = max(1, math.ceil(total / pageSize))
    safe_page = min(page, total_pages)
    paged = orders[(safe_page - 1) * pageSize : safe_page * pageSize]

    month_map: dict[str, dict] = {}
    status_counts: dict[str, int] = {}
    for o in orders:
        status_counts[o.status] = status_counts.get(o.status, 0) + 1
        if o.status == "cancelled":
            continue  # a cancelled order is not contract value
        m_key = o.order_month or "2026-12"
        entry = month_map.setdefault(m_key, {"month": m_key, "value": 0.0, "count": 0})
        entry["value"] = round(entry["value"] + o.total_contract_value_usd * fx, 2)
        entry["count"] += 1

    return {
        "items": [
            {
                "id": o.id,
                "rfq_id": o.rfq_id,
                "buyer_company_id": o.buyer_company_id,
                "buyer_name": companies.get(o.buyer_company_id, o.buyer_company_id),
                "supplier_company_id": o.supplier_company_id,
                "supplier_name": companies.get(o.supplier_company_id, o.supplier_company_id),
                "payment_status": o.payment_status,
                "payment_reference": o.payment_reference,
                "payment_declared_usd": o.payment_declared_usd,
                "payment_received_usd": o.payment_received_usd,
                "hs_code": o.hs_code,
                "destination_iso2": o.destination_iso2,
                "quantity": o.quantity,
                "agreed_unit_price_usd": o.agreed_unit_price_usd,
                "incoterm": o.incoterm,
                "total_contract_value_usd": o.total_contract_value_usd,
                "payment_terms": o.payment_terms,
                "documents_checklist": o.documents_checklist,
                "status": o.status,
                "order_month": o.order_month,
            }
            for o in paged
        ],
        "page": safe_page,
        "pageSize": pageSize,
        "total": total,
        "totalPages": total_pages,
        "funnel": [
            {"stage": "PO issued", "count": status_counts.get("po_issued", 0)},
            {"stage": "CoO & customs", "count": status_counts.get("coo_in_progress", 0)},
            {"stage": "In transit", "count": status_counts.get("shipped", 0)},
            {"stage": "Delivered", "count": status_counts.get("completed", 0)},
        ],
        "value_by_month": sorted(month_map.values(), key=lambda x: x["month"]),
    }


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
    if req.buyer_company_id == req.supplier_company_id:
        raise HTTPException(status_code=422, detail="Buyer and supplier must be different companies.")
    buyer_co = db.query(Company).filter(Company.id == req.buyer_company_id).first()
    supplier_co = db.query(Company).filter(Company.id == req.supplier_company_id).first()
    if not buyer_co or not supplier_co:
        raise HTTPException(status_code=404, detail="Buyer or supplier company not found")
    if actor.role != "admin" and actor.org_id != buyer_co.id and actor.org_id != buyer_co.tenant_id:
        raise HTTPException(status_code=403, detail="Only the buyer can issue a purchase order; suppliers respond through quotations.")
    require_verified_org(buyer_co, actor, "issue a purchase order")
    assert_no_demo_mix(buyer_co, supplier_co)
    require_owner_for_large_value(db, actor, req.quantity * req.agreed_unit_price_usd, "This purchase order")
    require_supplier_can_trade(supplier_co)
    if not db.query(Country).filter(Country.iso2 == req.destination_iso2.upper()).first():
        raise HTTPException(status_code=422, detail=f"Unknown destination country '{req.destination_iso2}'")
    if not db.query(HSCode).filter(HSCode.code == req.hs_code).first():
        raise HTTPException(status_code=422, detail=hs_not_found_message(db, req.hs_code))
    order_restriction = screen_destination(req.destination_iso2)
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
        order_month=datetime.now(timezone.utc).strftime("%Y-%m"),
    )
    db.add(order)
    write_audit_log(db, actor, "CREATE_ORDER", "trade_order", order.id, {"value_usd": order.total_contract_value_usd})
    db.commit()
    return {"id": order.id, "total_contract_value_usd": order.total_contract_value_usd, "status": order.status,
            "restriction_warning": order_restriction}


@router.patch("/orders/{order_id}/status", tags=["Trade Execution"])
def update_order_status(
    order_id: str,
    req: OrderStatusUpdateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    order = db.query(TradeOrder).filter(TradeOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    assert_org_access(
        actor,
        {order.buyer_company_id, order.supplier_company_id, order.tenant_id},
        "update purchase order status for another organization",
    )
    prev = order.status
    flow = ["po_issued", "coo_in_progress", "shipped", "completed"]
    if actor.role != "admin":
        if prev not in flow or flow.index(req.status) != flow.index(prev) + 1:
            raise HTTPException(
                status_code=409,
                detail=f"Invalid status transition {prev} -> {req.status}. Allowed next step: "
                f"{flow[flow.index(prev) + 1] if prev in flow and flow.index(prev) + 1 < len(flow) else 'none (order is final)'}.",
            )
        if req.status in ("coo_in_progress", "shipped") and actor.org_id not in {order.supplier_company_id}:
            raise HTTPException(status_code=403, detail="Only the supplier can mark production/shipping milestones.")
        if req.status == "completed" and actor.org_id not in {order.buyer_company_id, order.tenant_id}:
            raise HTTPException(status_code=403, detail="Only the buyer can confirm receipt and complete the order.")
    order.status = req.status
    write_audit_log(
        db, actor, "UPDATE_ORDER_STATUS", "trade_order", order.id, {"from": prev, "to": req.status}
    )
    for o in (order.buyer_company_id, order.supplier_company_id):
        if o != actor.org_id:
            notify(db, o, "order_status", f"Order {order.id} moved to {req.status.replace('_', ' ')}", "", "/?tab=orders")
    db.commit()
    return {"id": order.id, "status": order.status}


def _order_for_party(db: Session, order_id: str, actor: ActorContext) -> TradeOrder:
    order = db.query(TradeOrder).filter(TradeOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    assert_org_access(actor, {order.buyer_company_id, order.supplier_company_id, order.tenant_id}, "change another organization's order")
    return order


@router.post("/orders/{order_id}/payment/declare", tags=["Trade Execution"])
def declare_payment(order_id: str, req: PaymentDeclareRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Buyer records that it sent a payment (bank transfer / L-C). TradeBridge does not move money: the supplier confirms receipt."""
    order = _order_for_party(db, order_id, actor)
    if actor.role != "admin" and actor.org_id not in {order.buyer_company_id, order.tenant_id}:
        raise HTTPException(status_code=403, detail="Only the buyer can declare a payment.")
    if order.status in ("cancelled", "disputed"):
        raise HTTPException(status_code=409, detail=f"Payments cannot be recorded on an order that is {order.status}.")
    if order.payment_status == "paid":
        raise HTTPException(status_code=409, detail="This order is already fully paid.")
    if order.payment_declared_usd + req.amount_usd > order.total_contract_value_usd * 1.001:
        raise HTTPException(status_code=422, detail=f"Declared payments would exceed the contract value of ${order.total_contract_value_usd:,.2f}.")
    order.payment_declared_usd = round(order.payment_declared_usd + req.amount_usd, 2)
    order.payment_reference = req.reference.strip()
    if order.payment_status == "unpaid":
        order.payment_status = "declared"
    write_audit_log(db, actor, "DECLARE_PAYMENT", "trade_order", order.id, {"amount_usd": req.amount_usd, "reference": req.reference.strip()})
    notify(db, order.supplier_company_id, "payment_declared", f"Buyer declared a ${req.amount_usd:,.2f} payment on order {order.id}",
           f"Reference: {req.reference.strip()}. Confirm once it reaches your account.", "/?tab=orders")
    db.commit()
    return {"id": order.id, "payment_status": order.payment_status, "payment_declared_usd": order.payment_declared_usd}


@router.post("/orders/{order_id}/payment/confirm", tags=["Trade Execution"])
def confirm_payment(order_id: str, req: PaymentConfirmRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Supplier confirms the money actually arrived. Only the supplier can mark an order paid."""
    order = _order_for_party(db, order_id, actor)
    if actor.role != "admin" and actor.org_id != order.supplier_company_id:
        raise HTTPException(status_code=403, detail="Only the supplier can confirm that a payment was received.")
    if order.payment_declared_usd <= 0:
        raise HTTPException(status_code=409, detail="The buyer has not declared a payment yet.")
    if order.status in ("cancelled", "disputed"):
        raise HTTPException(status_code=409, detail=f"Payments cannot be confirmed on an order that is {order.status}.")
    if req.received_usd > order.payment_declared_usd * 1.001:
        raise HTTPException(status_code=422, detail="You cannot confirm more than the buyer declared.")
    order.payment_received_usd = round(req.received_usd, 2)
    order.payment_status = "paid" if req.received_usd >= order.total_contract_value_usd * 0.999 else "part_paid"
    write_audit_log(db, actor, "CONFIRM_PAYMENT", "trade_order", order.id, {"received_usd": req.received_usd, "status": order.payment_status})
    notify(db, order.buyer_company_id, "payment_confirmed", f"Supplier confirmed ${req.received_usd:,.2f} received on order {order.id}",
           "Order is fully paid." if order.payment_status == "paid" else "Part payment recorded.", "/?tab=orders")
    db.commit()
    return {"id": order.id, "payment_status": order.payment_status, "payment_received_usd": order.payment_received_usd}


@router.post("/orders/{order_id}/cancel", tags=["Trade Execution"])
def cancel_order(order_id: str, req: OrderReasonRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Either party may cancel before production starts (status po_issued). After that, raise a dispute instead."""
    order = _order_for_party(db, order_id, actor)
    if order.status != "po_issued":
        raise HTTPException(status_code=409, detail=f"An order that is '{order.status}' can no longer be cancelled; raise a dispute instead." if order.status in ("coo_in_progress", "shipped")
                            else f"An order that is '{order.status}' cannot be cancelled.")
    order.status = "cancelled"
    write_audit_log(db, actor, "CANCEL_ORDER", "trade_order", order.id, {"from": "po_issued", "reason": req.reason.strip()})
    for o in (order.buyer_company_id, order.supplier_company_id):
        if o != actor.org_id:
            notify(db, o, "order_cancelled", f"Order {order.id} was cancelled", req.reason.strip(), "/?tab=orders")
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/orders/{order_id}/dispute", tags=["Trade Execution"])
def dispute_order(order_id: str, req: OrderReasonRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Freeze an order in production or transit while a reviewer looks at it."""
    order = _order_for_party(db, order_id, actor)
    if order.status not in ("coo_in_progress", "shipped"):
        raise HTTPException(status_code=409, detail=f"Only orders in production or transit can be disputed (this one is '{order.status}').")
    prev = order.status
    order.status = "disputed"
    write_audit_log(db, actor, "DISPUTE_ORDER", "trade_order", order.id, {"from": prev, "reason": req.reason.strip()})
    for o in (order.buyer_company_id, order.supplier_company_id):
        if o != actor.org_id:
            notify(db, o, "order_disputed", f"Order {order.id} was disputed", req.reason.strip(), "/?tab=orders")
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/admin/orders/{order_id}/resolve", tags=["Trade Execution"])
def resolve_order_dispute(order_id: str, req: OrderResolveRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="Reviewer access only.")
    order = db.query(TradeOrder).filter(TradeOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "disputed":
        raise HTTPException(status_code=409, detail="This order is not in dispute.")
    opened = (db.query(AuditLog).filter(AuditLog.resource_type == "trade_order", AuditLog.resource_id == order.id, AuditLog.action == "DISPUTE_ORDER")
              .order_by(AuditLog.created_at.desc()).first())
    resume_to = (opened.details or {}).get("from", "coo_in_progress") if opened else "coo_in_progress"
    order.status = resume_to if req.outcome == "resume" else "cancelled"
    write_audit_log(db, actor, "RESOLVE_DISPUTE", "trade_order", order.id, {"outcome": req.outcome, "to": order.status, "note": req.note.strip()})
    for o in (order.buyer_company_id, order.supplier_company_id):
        notify(db, o, "order_resolved", f"Dispute on order {order.id} resolved: {order.status.replace('_', ' ')}", req.note.strip(), "/?tab=orders")
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/orders/{order_id}/documents", tags=["Trade Execution"])
def update_order_document_checklist(
    order_id: str,
    req: OrderDocumentUpdateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    order = db.query(TradeOrder).filter(TradeOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    assert_org_access(
        actor,
        {order.buyer_company_id, order.supplier_company_id, order.tenant_id},
        "update documents on another organization's order",
    )
    if req.status == "verified" and actor.role != "admin" and actor.org_id not in {order.buyer_company_id, order.tenant_id}:
        raise HTTPException(status_code=403, detail="Only the buyer or a reviewer can mark a document as verified.")
    docs = dict(order.documents_checklist or {})
    docs[req.document_name] = req.status
    order.documents_checklist = docs
    write_audit_log(
        db, actor, "UPDATE_ORDER_DOC", "trade_order", order.id, {"doc": req.document_name, "status": req.status}
    )
    db.commit()
    return {"id": order.id, "documents_checklist": order.documents_checklist}


@router.post("/freight/quotes", tags=["Financials"])
def estimate_freight_quote(req: FreightQuoteRequest, db: Session = Depends(get_db)):
    """The same freight figure the landed-cost calculator uses, for a whole consignment."""
    from app.services.routes_service import route_options

    cost = calculate_landed_cost(db, LandedCostRequest(
        origin_country=req.origin_country, destination_country=req.destination_country, hs_code=req.hs_code or "000000",
        quantity=1, unit_factory_cost_usd=LOW_VALUE_USD, unit_weight_kg=req.total_weight_kg, freight_mode=req.mode))
    line = next(li for li in cost.line_items if li.component == "International Ocean/Air Freight")
    try:
        options = route_options(db, req.origin_country, req.destination_country)["options"]
        days = next(o["transit_days"] for o in options if o["mode"] == ("AIR" if req.mode == "AIR" else "SEA"))
        transit = f"{days['min']}-{days['max']} days"
    except (LookupError, ValueError):
        transit = "not available"
    observed = line.source_id == "US_CENSUS_IMPORT_CHARGES"
    return {
        "origin_country": req.origin_country.upper(),
        "destination_country": req.destination_country.upper(),
        "mode": req.mode,
        "total_weight_kg": req.total_weight_kg,
        "estimated_freight_usd": line.total_usd,
        "estimated_transit_time": transit,
        "quote_type": "observed_average" if observed else "indicative_lane_benchmark",
        "source": line.source_label,
        "valid_until_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT23:59:59Z"),
    }


@router.get("/fx/rates", tags=["Financials"])
async def get_fx_rates(
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return await get_server_fx_rates(db, force_refresh=refresh)


@router.post("/risk/assess", tags=["Financials"])
def assess_trade_risk(req: RiskAssessRequest, db: Session = Depends(get_db)):
    from app.services.risk_service import assess_risk

    return assess_risk(db, req.company_id, req.destination_country.upper(), req.payment_method, req.transaction_value_usd)


@router.post("/advisor/ask", response_model=AdvisorQueryResponse, tags=["AI Advisor"])
def advisor_ask(
    req: AdvisorQueryRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_org_id: str | None = Header(default=None),
    x_role: str | None = Header(default=None),
):
    """Public deterministic answer; signed-in users also get LLM wording when the operator enabled it."""
    org_id = None
    try:
        actor = get_actor_context(authorization, x_user_id, x_org_id, x_role, db)
        if actor.auth_method == "jwt_bearer":
            org_id = actor.org_id
    except HTTPException:
        org_id = None
    return answer_trade_question(db, req, llm_org_id=org_id)


@router.get("/external/providers-status", tags=["Data Provenance"])
async def external_providers_status():
    return await fetch_live_external_status()


@router.post("/ingestion/comtrade-preview", tags=["Data Provenance"])
async def trigger_comtrade_preview_ingestion(
    reporter_iso2: str = Query(default="IN"),
    hs_code: str = Query(default="850152"),
    period: str = Query(default="2023"),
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
def list_ingestion_snapshots(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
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


@router.post("/ingestion/on-demand", tags=["Data Provenance"])
async def trigger_on_demand_ingestion(
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    destination: str | None = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    res = await ensure_trade_coverage_on_demand(
        db, hs_code=hs_code, origin_iso2=origin, dest_iso2=destination, force_refresh=force_refresh
    )
    invalidate_trade_caches(hs_code)
    write_audit_log(
        db, actor, "ON_DEMAND_INGESTION", "trade_observation", hs_code, res
    )
    db.commit()
    return res


@router.post("/ingestion/jobs", tags=["Data Provenance"])
def enqueue_background_ingestion(
    background_tasks: BackgroundTasks,
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    destination: str | None = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Queue an asynchronous trade ingestion & tariff refresh job (Redis queue or FastAPI background worker)."""
    job, dispatch_mode = create_pending_ingestion_job(
        db,
        hs_code=hs_code,
        origin_iso2=origin,
        dest_iso2=destination,
        force_refresh=force_refresh,
    )
    if dispatch_mode == "in_process_async":
        background_tasks.add_task(execute_ingestion_job, job.id, force_refresh=force_refresh)
    write_audit_log(
        db,
        actor,
        "ENQUEUE_INGESTION_JOB",
        "ingestion_job",
        job.id,
        {"hs_code": hs_code, "dispatch_mode": dispatch_mode},
    )
    db.commit()
    return {
        "job_id": job.id,
        "hs_code": job.hs_code,
        "origin_iso2": job.origin_iso2,
        "destination_iso2": job.destination_iso2,
        "status": job.status,
        "dispatch_mode": dispatch_mode,
        "started_at": job.started_at.isoformat(),
    }


@router.get("/ingestion/jobs", tags=["Data Provenance"])
def list_ingestion_jobs(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """List background/on-demand ingestion jobs and live cache telemetry."""
    jobs = db.query(IngestionJob).order_by(IngestionJob.started_at.desc()).limit(25).all()
    return {
        "cache": cache_service.status(),
        "items": [
            {
                "id": j.id,
                "hs_code": j.hs_code,
                "origin_iso2": j.origin_iso2,
                "destination_iso2": j.destination_iso2,
                "status": j.status,
                "attempts": j.attempts,
                "records_ingested": j.records_ingested,
                "error_message": j.error_message,
                "started_at": j.started_at.isoformat(),
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in jobs
        ],
    }


def _authorized_orgs_for_resource(db: Session, resource_type: str, resource_id: str, actor: ActorContext) -> set[str]:
    if resource_type == "order":
        order = db.query(TradeOrder).filter(TradeOrder.id == resource_id).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        return {order.buyer_company_id, order.supplier_company_id, order.tenant_id}
    if resource_type == "company":
        comp = db.query(Company).filter(Company.id == resource_id).first()
        if not comp:
            raise HTTPException(status_code=404, detail="Company not found")
        return {comp.id, comp.tenant_id}
    if resource_type == "rfq":
        rfq = db.query(RFQ).filter(RFQ.id == resource_id).first()
        if not rfq:
            raise HTTPException(status_code=404, detail="RFQ not found")
        return {rfq.buyer_company_id, rfq.tenant_id}
    return {actor.org_id}


def _serialize_doc(doc: DocumentVault) -> dict:
    exp, sig = create_signed_download_params(doc.id, doc.tenant_id)
    return {
        "id": doc.id,
        "tenant_id": doc.tenant_id,
        "resource_type": doc.resource_type,
        "resource_id": doc.resource_id,
        "doc_category": doc.doc_category,
        "filename": doc.filename,
        "content_type": doc.content_type,
        "size_bytes": doc.size_bytes,
        "sha256_hex": doc.sha256_hex,
        "storage_backend": doc.storage_backend,
        "uploaded_by_user_id": doc.uploaded_by_user_id,
        "created_at": doc.created_at.isoformat(),
        "signed_download_path": f"/documents/{doc.id}/download?exp={exp}&sig={sig}",
    }


@router.post("/documents/upload", tags=["Document Vault"])
async def upload_vault_document(
    resource_type: str = Form(default="order"),
    resource_id: str = Form(...),
    doc_category: str = Form(default="commercial_invoice"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    allowed_orgs = _authorized_orgs_for_resource(db, resource_type, resource_id, actor)
    assert_org_access(actor, allowed_orgs, f"upload {resource_type} documents for another organization")
    raw = await file.read(settings.document_max_upload_bytes + 1)  # never buffer more than the limit
    safe_name, ctype, sha_hex = validate_upload_file(file.filename or "document.pdf", file.content_type, raw)
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    backend_name, storage_key = save_document_bytes(actor.org_id, doc_id, safe_name, raw)

    doc = DocumentVault(
        id=doc_id,
        tenant_id=actor.org_id,
        resource_type=resource_type,
        resource_id=resource_id,
        doc_category=doc_category,
        filename=safe_name,
        content_type=ctype,
        size_bytes=len(raw),
        sha256_hex=sha_hex,
        storage_backend=backend_name,
        storage_key=storage_key,
        uploaded_by_user_id=actor.user_id,
    )
    db.add(doc)

    if resource_type == "order":
        order = db.query(TradeOrder).filter(TradeOrder.id == resource_id).first()
        if order:
            docs_map = dict(order.documents_checklist or {})
            docs_map[doc_category] = "uploaded"  # a reviewer/counterparty verifies; uploading alone proves nothing
            order.documents_checklist = docs_map

    write_audit_log(
        db,
        actor,
        "UPLOAD_VAULT_DOCUMENT",
        "document",
        doc_id,
        {"resource_type": resource_type, "resource_id": resource_id, "sha256": sha_hex},
    )
    db.commit()
    db.refresh(doc)
    return _serialize_doc(doc)


@router.get("/documents", tags=["Document Vault"])
def list_vault_documents(
    resource_type: str | None = Query(default=None),
    resource_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(DocumentVault)
    if resource_type:
        q = q.filter(DocumentVault.resource_type == resource_type)
    if resource_id:
        q = q.filter(DocumentVault.resource_id == resource_id)
    if actor.role != "admin":  # filter in SQL so other organizations' files cannot use up the row limit
        own_orders = db.query(TradeOrder.id).filter(
            (TradeOrder.buyer_company_id == actor.org_id) | (TradeOrder.supplier_company_id == actor.org_id) | (TradeOrder.tenant_id == actor.org_id))
        q = q.filter((DocumentVault.tenant_id == actor.org_id)
                     | ((DocumentVault.resource_type == "order") & DocumentVault.resource_id.in_(own_orders)))
    return [_serialize_doc(doc) for doc in q.order_by(DocumentVault.created_at.desc()).limit(200).all()]


@router.post("/documents/{doc_id}/signed-url", tags=["Document Vault"])
def create_document_signed_url(
    doc_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    doc = db.query(DocumentVault).filter(DocumentVault.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    allowed = _authorized_orgs_for_resource(db, doc.resource_type, doc.resource_id, actor)
    allowed.add(doc.tenant_id)
    assert_org_access(actor, allowed, "generate signed download links for another organization's document")
    return _serialize_doc(doc)


@router.get("/documents/{doc_id}/download", tags=["Document Vault"])
def download_vault_document(
    doc_id: str,
    exp: int = Query(...),
    sig: str = Query(...),
    db: Session = Depends(get_db),
):
    doc = db.query(DocumentVault).filter(DocumentVault.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_signed_download_params(doc.id, doc.tenant_id, exp, sig)
    content = read_document_bytes(doc.storage_key, doc.storage_backend)
    return Response(
        content=content,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/ingestion/prefetch", tags=["Data Provenance"])
async def trigger_portfolio_prefetch(
    limit_hs: int = Query(default=4, ge=1, le=10),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    if actor.role != "admin":
        raise HTTPException(status_code=403, detail="Only platform administrators can trigger bulk prefetch.")
    return await prefetch_portfolio_hs_codes(db, limit_hs=limit_hs)


@router.get("/preferences", response_model=UserPreferenceSchema, tags=["Settings & Integrations"])
def get_preferences(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    pref = db.query(UserPreference).filter(UserPreference.tenant_id == actor.org_id).first()
    if not pref:
        pref = db.query(UserPreference).filter(UserPreference.tenant_id == "default").first()
    if not pref:
        return UserPreferenceSchema(tenant_id=actor.org_id)
    return UserPreferenceSchema(
        tenant_id=actor.org_id,
        theme=pref.theme if pref.theme in {"light", "dark"} else "light",
        accent=pref.accent if pref.accent in {"teal", "indigo", "emerald", "amber", "slate"} else "teal",
        density=pref.density if pref.density in {"comfortable", "compact"} else "comfortable",
        default_hs_code=pref.default_hs_code,
        default_currency=pref.default_currency,
    )


@router.put("/preferences", response_model=UserPreferenceSchema, tags=["Settings & Integrations"])
def update_preferences(
    req: UserPreferenceSchema,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    tid = actor.org_id
    pref = db.query(UserPreference).filter(UserPreference.tenant_id == tid).first()
    if not pref:
        pref = UserPreference(tenant_id=tid)
        db.add(pref)
    pref.theme = req.theme
    pref.accent = req.accent
    pref.density = req.density
    pref.default_hs_code = req.default_hs_code
    pref.default_currency = req.default_currency
    pref.updated_at = datetime.now(timezone.utc)
    db.commit()
    return UserPreferenceSchema(
        tenant_id=tid,
        theme=pref.theme,
        accent=pref.accent,
        density=pref.density,
        default_hs_code=pref.default_hs_code,
        default_currency=pref.default_currency,
    )


@router.get("/integrations", tags=["Settings & Integrations"])
def list_integrations(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(IntegrationSetting).order_by(IntegrationSetting.created_at.desc()).all()
    if actor.role != "admin":
        q = [i for i in q if i.tenant_id == actor.org_id]
    return [
        {
            "id": i.id,
            "kind": i.kind,
            "name": i.name,
            "target": i.target,
            "schedule_cron": i.schedule_cron,
            "secret_prefix": i.secret_prefix,
            "enabled": i.enabled,
            "config_json": i.config_json,
            "created_at": i.created_at.isoformat(),
            "last_triggered_at": i.last_triggered_at.isoformat() if i.last_triggered_at else None,
            "next_run_at": i.next_run_at.isoformat() if i.next_run_at else None,
            "last_result": i.last_result,
            "needs_replacing": i.kind == "api_key" and not i.key_hash,  # created before keys worked
        }
        for i in q
    ]


@router.post("/integrations", tags=["Settings & Integrations"])
def create_integration(
    req: IntegrationCreateRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    if req.kind == "webhook" and req.target.strip():
        ok_url, reason = validate_webhook_target_url(req.target)
        if not ok_url:
            raise HTTPException(status_code=400, detail=reason)
    billing.assert_within(db, actor.org_id, "integrations",
                          db.query(IntegrationSetting.id).filter(IntegrationSetting.tenant_id == actor.org_id).count())
    next_run_at = None
    if req.kind in ("scheduled_report", "outlook"):
        try:
            now = datetime.now(timezone.utc)
            next_run_at = cron.next_run(req.schedule_cron, now)
            if req.kind == "scheduled_report" and cron.shortest_gap(req.schedule_cron, now) < timedelta(hours=1):
                raise ValueError("Digests can run at most once an hour.")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if req.kind == "scheduled_report" and not member_email(db, actor.org_id, req.target):
        raise HTTPException(status_code=422, detail="Digests can only go to people in your organization. Invite this address to your team first.")

    raw_secret = f"tb_live_{secrets.token_hex(16)}" if req.kind in {"api_key", "google_sheets"} else secrets.token_urlsafe(12)
    secret_prefix = raw_secret[:14] + "…"
    cfg = dict(req.config_json)
    if req.kind == "webhook":
        cfg["token_hash"] = secrets.token_hex(32)  # the signing secret, shown to the organization so it can verify deliveries
    if req.kind == "google_sheets":
        feed_token = secrets.token_urlsafe(16)
        cfg["feed_token"] = feed_token
    if req.kind == "outlook":
        cfg["feed_token"] = secrets.token_urlsafe(16)

    item = IntegrationSetting(
        id=f"int_{uuid.uuid4().hex[:8]}",
        tenant_id=actor.org_id,
        kind=req.kind,
        name=req.name,
        target=req.target,
        schedule_cron=req.schedule_cron,
        secret_prefix=secret_prefix,
        enabled=True,
        config_json=cfg,
        key_hash=hashlib.sha256(raw_secret.encode("utf-8")).hexdigest() if req.kind == "api_key" else None,
        next_run_at=next_run_at if req.kind == "scheduled_report" else None,
    )
    db.add(item)
    write_audit_log(db, actor, "CREATE_INTEGRATION", "integration", item.id, {"kind": req.kind})
    db.commit()
    return {
        "id": item.id,
        "kind": item.kind,
        "name": item.name,
        "secret_once": raw_secret if req.kind == "api_key" else None,
        "secret_prefix": secret_prefix,
        "config_json": cfg,
    }


@router.delete("/integrations/{integration_id}", tags=["Settings & Integrations"])
def delete_integration(
    integration_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    item = db.query(IntegrationSetting).filter(IntegrationSetting.id == integration_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Integration not found")
    assert_org_access(actor, {item.tenant_id}, "delete another organization's integration")
    db.query(WebhookDelivery).filter(WebhookDelivery.integration_id == integration_id).delete(synchronize_session=False)
    db.delete(item)
    write_audit_log(db, actor, "DELETE_INTEGRATION", "integration", integration_id, {})
    db.commit()
    return {"deleted": integration_id}


@router.post("/integrations/{integration_id}/test", tags=["Settings & Integrations"])
async def test_integration_delivery(
    integration_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    item = db.query(IntegrationSetting).filter(IntegrationSetting.id == integration_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Integration not found")
    assert_org_access(actor, {item.tenant_id}, "trigger another organization's integration")
    if item.kind not in ("webhook", "scheduled_report"):
        raise HTTPException(status_code=422, detail="Only webhooks and email digests can be tested.")
    now = datetime.now(timezone.utc)
    if item.kind == "scheduled_report":
        last = item.last_triggered_at
        if last and (now - (last if last.tzinfo else last.replace(tzinfo=timezone.utc))).total_seconds() < 60:
            raise HTTPException(status_code=429, detail="Please wait a minute before sending this digest again.")
        item.last_triggered_at = now
        db.commit()
        _ok, item.last_result = send_digest(db, item)
        db.commit()
        return {"id": item.id, "kind": item.kind, "status": item.last_result, "triggered_at": now.isoformat()}
    item.last_triggered_at = now
    deliveries = await dispatch_webhook_event(
        db,
        tenant_id=item.tenant_id,
        event_type="tradebridge.report.ready",
        payload={"integration_name": item.name, "kind": item.kind, "target": item.target},
        integration_id=item.id,
    )
    db.commit()
    d = deliveries[0] if deliveries else None
    return {
        "id": item.id,
        "kind": item.kind,
        "status": d["delivery_status"] if d else "test_payload_dispatched_dry_run",
        "triggered_at": item.last_triggered_at.isoformat(),
        "signature_header": d["signature_header"] if d else "",
        "preview": {
            "event": "tradebridge.report.ready",
            "tenant": actor.org_id,
            "target": item.target,
        },
    }


@router.get("/integrations/deliveries", tags=["Settings & Integrations"])
def list_webhook_deliveries(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(WebhookDelivery)
    if actor.role != "admin":
        q = q.filter(WebhookDelivery.tenant_id == actor.org_id)
    rows = q.order_by(WebhookDelivery.created_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "integration_id": r.integration_id,
            "event_type": r.event_type,
            "target_url": r.target_url,
            "signature_header": r.signature_header,
            "delivery_status": r.delivery_status,
            "http_status": r.http_status,
            "attempts": r.attempts,
            "response_snippet": r.response_snippet,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def _feed(db: Session, kind: str, token: str) -> IntegrationSetting:
    """The feed's address is its password: unknown or deleted feeds must not answer."""
    for item in db.query(IntegrationSetting).filter(IntegrationSetting.kind == kind, IntegrationSetting.enabled.is_(True)):
        if hmac.compare_digest(str((item.config_json or {}).get("feed_token", "")).encode(), token.encode()):
            return item
    raise HTTPException(status_code=404, detail="Feed not found")


@router.get("/integrations/feeds/sheets/{feed_token}.csv", tags=["Settings & Integrations"])
def google_sheets_live_csv_feed(
    feed_token: str,
    hs_code: str = Query(default="850152"),
    origin: str = Query(default="IN"),
    db: Session = Depends(get_db),
):
    """Live Google Sheets =IMPORTDATA(...) CSV feed of TradeBridge opportunities."""
    _feed(db, "google_sheets", feed_token)
    opps = find_export_opportunities(
        db,
        OpportunitySearchRequest(origin_country=origin, hs_code=hs_code, page=1, pageSize=50),
    )
    rows = [
        {
            "iso2": m.country_iso2,
            "country": m.country_name,
            "region": m.region,
            "import_value_usd": m.import_value_usd,
            "import_quantity": m.import_quantity,
            "quantity_unit": m.quantity_unit,
            "yoy_growth_pct": m.yoy_growth_pct,
            "effective_duty_pct": m.effective_duty_pct,
            "margin_pct": m.scores.margin_pct,
            "priority_score": m.scores.overall_priority_score,
            "verdict": m.verdict.verdict if m.verdict else "Watch",
        }
        for m in opps.items
    ]
    csv_data = generate_csv_bytes(rows)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'inline; filename="tradebridge-{hs_code}-{feed_token}.csv"'},
    )


@router.get("/integrations/feeds/outlook/{feed_token}.ics", tags=["Settings & Integrations"])
def outlook_calendar_feed(
    feed_token: str,
    hs_code: str = Query(default="850152"),
    db: Session = Depends(get_db),
):
    item = _feed(db, "outlook", feed_token)
    when = datetime.now(timezone.utc)
    runs = []
    try:
        for _ in range(20):
            when = cron.next_run(item.schedule_cron, when)
            runs.append(when)
    except ValueError:
        pass  # an old feed saved with an invalid schedule has no events
    ics = generate_ics_bytes(f"TradeBridge export brief (HS {hs_code})", f"Review your markets: {settings.public_web_url}/reports", item.schedule_cron, runs)
    return Response(
        content=ics,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="tradebridge-schedule-{feed_token}.ics"'},
    )


@router.post("/export", tags=["Exports"])
def export_report_file(req: ExportTableRequest):
    """Export any TradeBridge table or report payload to CSV, XLSX, PDF, or Outlook ICS."""
    if req.format == "csv":
        data = generate_csv_bytes(req.rows)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="tradebridge-export.csv"'},
        )
    if req.format == "xlsx":
        data = generate_xlsx_bytes(req.title, req.rows)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="tradebridge-export.xlsx"'},
        )
    if req.format == "pdf":
        data = generate_pdf_bytes(req.title, req.subtitle, req.summary_lines, req.rows)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="tradebridge-report.pdf"'},
        )
    data = generate_ics_bytes(req.title, req.subtitle or "TradeBridge Report Digest", "Weekly")
    return Response(
        content=data,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="tradebridge-digest.ics"'},
    )


def _alert_payload(rule: AlertRule) -> dict:
    from app.services.alerts import describe

    st = rule.last_state or {}
    return {
        "id": rule.id, "name": rule.name, "kind": rule.kind, "description": describe(rule), "hs_code": rule.hs_code,
        "origin_iso2": rule.origin_iso2, "destination_iso2": rule.destination_iso2, "threshold": rule.threshold,
        "channel": rule.channel, "is_active": rule.is_active, "triggered": bool(st.get("triggered")),
        "current_value": st.get("value"), "detail": st.get("detail"), "checked_at": st.get("checked_at"),
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


@router.get("/alerts", tags=["Alerts"])
def list_alerts(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Your organization's alert rules with their last evaluated state. Read-only: it never evaluates or sends mail."""
    rules = db.query(AlertRule).filter(AlertRule.tenant_id == actor.org_id).order_by(AlertRule.created_at.desc()).all()
    return [_alert_payload(r) for r in rules]


@router.post("/alerts/evaluate", tags=["Alerts"])
def evaluate_alerts(db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    """Re-check your organization's rules now instead of waiting for the background sweep. Each trigger is delivered once."""
    from app.services.alerts import check_rule

    rules = db.query(AlertRule).filter(AlertRule.tenant_id == actor.org_id, AlertRule.is_active.is_(True)).all()
    triggered = sum(check_rule(db, rule) for rule in rules)
    return {"evaluated": len(rules), "newly_triggered": triggered}


@router.post("/alerts", tags=["Alerts"])
def create_alert(req: AlertCreateRequest, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    from app.services.alerts import initialize

    if not db.query(Country).filter(Country.iso2 == req.destination_iso2).first():
        raise HTTPException(status_code=422, detail=f"Unknown destination country '{req.destination_iso2}'")
    if req.kind != "restriction_change" and not req.hs_code:
        raise HTTPException(status_code=422, detail="This alert needs an HS code.")
    if req.kind in ("tariff_below", "tariff_above") and (not req.origin_iso2 or req.threshold is None):
        raise HTTPException(status_code=422, detail="Tariff alerts need an origin country and a duty threshold (%).")
    if req.kind == "market_import_above" and req.threshold is None:
        raise HTTPException(status_code=422, detail="Market-size alerts need a USD threshold.")
    alert_count = db.query(AlertRule).filter(AlertRule.tenant_id == actor.org_id).count()
    billing.assert_within(db, actor.org_id, "alerts", alert_count)
    if alert_count >= 50:
        raise HTTPException(status_code=409, detail="You can keep up to 50 alerts; delete one first.")
    rule = AlertRule(
        id=f"alr_{uuid.uuid4().hex[:10]}", tenant_id=actor.org_id, user_id=actor.user_id, name=req.name.strip(),
        kind=req.kind, hs_code=req.hs_code, origin_iso2=req.origin_iso2, destination_iso2=req.destination_iso2,
        threshold=req.threshold, channel=req.channel, last_state={},
    )
    db.add(rule)
    initialize(db, rule)  # records the baseline and current value
    write_audit_log(db, actor, "CREATE_ALERT", "alert_rule", rule.id, {"kind": rule.kind})
    db.commit()
    return _alert_payload(rule)


@router.delete("/alerts/{alert_id}", tags=["Alerts"])
def delete_alert(alert_id: str, db: Session = Depends(get_db), actor: ActorContext = Depends(get_actor_context)):
    rule = db.query(AlertRule).filter(AlertRule.id == alert_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert not found")
    assert_org_access(actor, {rule.tenant_id}, "delete another organization's alert")
    db.delete(rule)
    db.commit()
    return {"ok": True}


@router.get("/routes/options", tags=["Trade Intelligence"])
def transport_route_options(
    origin: str = Query(..., min_length=2, max_length=2),
    destination: str = Query(..., min_length=2, max_length=2),
    db: Session = Depends(get_db),
):
    """Indicative sea/air options (distance, transit time) between two countries; road/rail are reported as not modelled."""
    from app.services.routes_service import route_options

    try:
        return route_options(db, origin, destination)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/trade/outlook", tags=["Trade Intelligence"])
def trade_outlook(
    hs_code: str = Query(..., pattern=r"^\d{6}$"),
    destination: str = Query(..., min_length=2, max_length=2),
    db: Session = Depends(get_db),
):
    """Past (reported years), present (latest year, top suppliers) and a transparent projection for one market.

    The projection is a straight extrapolation of the observed compound growth, with a range from the weakest to the
    strongest observed year-on-year change. It is not a forecast: it ignores prices, tariffs, sanctions and shocks.
    """
    from app.db.models import BilateralTradeFlow

    dest = destination.upper()
    rows = (
        db.query(TradeObservation)
        .filter(TradeObservation.reporter_iso2 == dest, TradeObservation.hs_code == hs_code,
                TradeObservation.flow == "IMPORT", TradeObservation.is_active.is_(True))
        .order_by(TradeObservation.period.asc())
        .all()
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No import data for this market and product")
    history = [{"year": int(r.period), "value_usd": round(r.trade_value_usd), "weight_kg": round(r.net_weight_kg)} for r in rows]
    values = [h["value_usd"] for h in history]
    yoys = [(b / a - 1.0) for a, b in zip(values, values[1:]) if a > 0]
    projection, method, confidence = [], None, "none"
    if len(values) >= 3 and values[0] > 0 and all(v > 0 for v in values):
        n = len(values) - 1
        cagr = (values[-1] / values[0]) ** (1.0 / n) - 1.0
        lo, hi = (min(yoys), max(yoys)) if yoys else (cagr, cagr)
        last_year = history[-1]["year"]
        for k in (1, 2):
            projection.append({
                "year": last_year + k,
                "value_usd": round(values[-1] * (1 + cagr) ** k),
                "low_usd": round(values[-1] * (1 + min(lo, cagr)) ** k),
                "high_usd": round(values[-1] * (1 + max(hi, cagr)) ** k),
            })
        confidence = "low" if (len(values) < 4 or (hi - lo) > 0.35) else "medium"
        method = (f"Extrapolates the {cagr * 100:+.1f}% compound annual growth seen {history[0]['year']}-{last_year}; "
                  f"the range uses the weakest ({lo * 100:+.1f}%) and strongest ({hi * 100:+.1f}%) year observed. "
                  "Not a forecast: it ignores prices, tariffs, sanctions and shocks.")
    latest = history[-1]["year"]
    sup = (
        db.query(BilateralTradeFlow.partner_iso2, BilateralTradeFlow.trade_value_usd)
        .filter(BilateralTradeFlow.reporter_iso2 == dest, BilateralTradeFlow.hs_code == hs_code,
                BilateralTradeFlow.period == str(latest), BilateralTradeFlow.is_active.is_(True))
        .order_by(BilateralTradeFlow.trade_value_usd.desc())
        .limit(8)
        .all()
    )
    total = history[-1]["value_usd"] or 1
    names = {c.iso2: c for c in db.query(Country).filter(Country.iso2.in_([x[0] for x in sup])).all()}
    return {
        "hs_code": hs_code, "destination": dest, "history": history, "projection": projection, "projection_method": method,
        "projection_confidence": confidence,
        "top_suppliers": [
            {"iso2": iso, "name": names[iso].name if iso in names else iso, "flag": names[iso].flag_emoji if iso in names else "",
             "value_usd": round(v), "share_pct": round(v / total * 100, 1)}
            for iso, v in sup
        ],
        "source": "CEPII BACI (reconciled UN Comtrade); suppliers under $100k are not listed",
    }


@router.get("/audit-logs", tags=["Security & Audit"])
def list_audit_logs(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    q = db.query(AuditLog)
    if actor.role != "admin":
        q = q.filter(AuditLog.actor_org_id == actor.org_id)
    rows = q.order_by(AuditLog.created_at.desc()).limit(50).all()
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
