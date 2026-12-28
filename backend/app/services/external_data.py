from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pycountry
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Company, Country, DataSource, FxRate, HSCode, IngestionJob, RawIngestionSnapshot, TradeObservation

FX_TTL_HOURS = 1

# Non-ISO-4217, territory pegs, IMF SDR, offshore units, and precious metals to exclude
EXCLUDED_CURRENCY_CODES = {
    "FOK",
    "KID",
    "TVD",
    "GGP",
    "IMP",
    "JEP",
    "SLL",
    "CNH",
    "CLF",
    "XDR",
    "XAU",
    "XAG",
    "XPT",
    "XPD",
    "XBA",
    "XBB",
    "XBC",
    "XBD",
    "XTS",
    "XXX",
    "XSU",
    "XUA",
    "VES",
    "SSP",
    "ZWL",
}

VALID_ISO4217_CODES: frozenset[str] = frozenset(
    c.alpha_3.upper()
    for c in pycountry.currencies
    if getattr(c, "alpha_3", None) and c.alpha_3.upper() not in EXCLUDED_CURRENCY_CODES
)


def is_valid_iso4217(code: str) -> bool:
    return code.upper() in VALID_ISO4217_CODES


async def get_server_fx_rates(db: Session, force_refresh: bool = False) -> dict:
    """Return server-cached valid ISO-4217 USD-based FX rates, purging non-ISO codes."""
    now = datetime.now(timezone.utc)
    # Remove any non-ISO-4217 or excluded currency rows from DB
    all_rows = db.query(FxRate).all()
    invalid_codes = [r.currency for r in all_rows if not is_valid_iso4217(r.currency)]
    if invalid_codes:
        db.query(FxRate).filter(FxRate.currency.in_(invalid_codes)).delete(synchronize_session=False)
        db.commit()
        all_rows = db.query(FxRate).all()

    is_stale = True
    if all_rows:
        latest_dt = max(
            (r.fetched_at.replace(tzinfo=timezone.utc) if r.fetched_at.tzinfo is None else r.fetched_at)
            for r in all_rows
        )
        is_stale = (now - latest_dt) > timedelta(hours=FX_TTL_HOURS)

    if (is_stale or force_refresh) and settings.enable_live_external_fetch:
        try:
            async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
                resp = await client.get("https://open.er-api.com/v6/latest/USD")
                if resp.status_code == 200:
                    data = resp.json()
                    rates_map = data.get("rates", {})
                    if isinstance(rates_map, dict) and rates_map:
                        for cur, rate in rates_map.items():
                            code = str(cur).upper()[:8]
                            if not is_valid_iso4217(code):
                                continue
                            val = float(rate)
                            existing = db.query(FxRate).filter(FxRate.currency == code).first()
                            if existing:
                                existing.rate_from_usd = val
                                existing.fetched_at = now
                                existing.source = "open.er-api.com"
                            else:
                                db.add(
                                    FxRate(
                                        currency=code,
                                        rate_from_usd=val,
                                        source="open.er-api.com",
                                        fetched_at=now,
                                    )
                                )
                        db.commit()
                        all_rows = db.query(FxRate).all()
        except Exception:
            pass  # Serve cached DB rates if external FX endpoint is unreachable

    rate_dict = {
        r.currency: round(r.rate_from_usd, 6)
        for r in all_rows
        if is_valid_iso4217(r.currency)
    }
    if "USD" not in rate_dict:
        rate_dict["USD"] = 1.0
    fetched = max((r.fetched_at for r in all_rows), default=now).isoformat()
    return {
        "base": "USD",
        "rates": dict(sorted(rate_dict.items())),
        "source": all_rows[0].source if all_rows else "db_cache",
        "fetched_at": fetched,
        "cached": not is_stale,
    }


def request_memo(db: Session, key: tuple, compute):
    """Memoise a lookup for the lifetime of one DB session (= one API request), killing N+1 query loops."""
    memo = db.info.setdefault("request_memo", {})
    if key not in memo:
        memo[key] = compute()
    return memo[key]


def get_fx_multiplier(db: Session, currency: str) -> float:
    cur = currency.upper()
    if cur == "USD" or not is_valid_iso4217(cur):
        return 1.0
    row = request_memo(db, ("fx", cur), lambda: db.query(FxRate).filter(FxRate.currency == cur).first())
    return float(row.rate_from_usd) if row else 1.0


def get_fx_timestamp(db: Session, currency: str) -> str:
    cur = currency.upper()
    row = db.query(FxRate).filter(FxRate.currency == cur).first()
    if not row:
        row = db.query(FxRate).filter(FxRate.currency == "USD").first()
    return row.fetched_at.strftime("%d %b %Y %H:%M UTC") if row and row.fetched_at else ""


_FALLBACK_SOURCE_NAMES = {
    "UN_COMTRADE_API": "UN Comtrade Official API",
    "UN_COMTRADE_PUBLIC_PREVIEW": "UN Comtrade Public Preview",
    "WTO_INDIA_FTA_SCHEDULES": "WTO India FTA Schedules",
    "WTO_WITS_UNCTAD_TRAINS": "WTO WITS / UNCTAD TRAINS",
    "WORLD_BANK_WDI_APPLIED_MEAN": "World Bank WDI Mean Tariff",
    "OPEN_ER_API_FX": "ExchangeRate-API (ISO-4217)",
    "TRADEBRIDGE_FREIGHT_BENCHMARK": "TradeBridge Maritime & Air Lane Model",
    "COUNTRY_VAT_REGISTRY": "National VAT / GST Statutory Schedule",
}


def format_source_label(db: Session, source_id: str, status: str = "official", retrieved_at: str = "") -> str:
    """Resolve raw source enum & timestamp to a clear human-readable provenance label."""
    ds = request_memo(db, ("ds", source_id), lambda: db.query(DataSource).filter(DataSource.id == source_id).first())
    name = ds.name if ds else _FALLBACK_SOURCE_NAMES.get(source_id, source_id.replace("_", " ").title())
    status_clean = (
        "official"
        if status in {"LIVE_INGESTED_OFFICIAL", "official"}
        else ("official mean fallback" if status == "WDI_COUNTRY_MEAN" else status.replace("_", " ").lower())
    )
    date_part = ""
    raw_date = (retrieved_at or (ds.retrieved_at if ds else "") or "").strip()
    if raw_date:
        try:
            dt = datetime.strptime(raw_date[:10], "%Y-%m-%d")
            date_part = f", retrieved {dt.strftime('%d %b %Y')}"
        except ValueError:
            date_part = f", {raw_date[:10]}"
    return f"{name} · {status_clean}{date_part}"


async def fetch_live_external_status() -> dict:
    """Probe public trade APIs non-destructively."""
    if not settings.enable_live_external_fetch:
        return {"live_fetch_enabled": False, "providers": {}}

    providers = {
        "un_comtrade_public_preview": {
            "url": "https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=699&cmdCode=850152&period=2023&partnerCode=0",
            "license": "500 records/call preview (Internal Use); commercial SaaS requires Pro 2",
        },
        "wto_api_portal": {
            "url": "https://apiportal.wto.org/",
            "license": "Free public API key (~10 req/s)",
        },
        "world_bank_countries": {
            "url": "https://api.worldbank.org/v2/country?format=json&per_page=10",
            "license": "CC-BY 4.0 Open Data",
        },
        "open_er_api_fx": {
            "url": "https://open.er-api.com/v6/latest/USD",
            "license": "Open daily FX rates (ISO 4217 filtered)",
        },
    }

    results: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
        for key, meta in providers.items():
            try:
                resp = await client.get(meta["url"])
                results[key] = {
                    "reachable": resp.status_code < 500,
                    "http_status": resp.status_code,
                    "license": meta["license"],
                }
            except Exception as exc:
                results[key] = {
                    "reachable": False,
                    "error": str(exc),
                    "license": meta["license"],
                }
    return {"live_fetch_enabled": True, "providers": results}


async def _refresh_world_bank_tariff_for_country(client: httpx.AsyncClient, db: Session, iso2: str) -> bool:
    country = db.query(Country).filter(Country.iso2 == iso2.upper()).first()
    if not country or not country.iso3:
        return False
    try:
        url = (
            f"https://api.worldbank.org/v2/country/{country.iso3.upper()}"
            f"/indicator/TM.TAX.MRCH.WM.AR.ZS?format=json&mrv=3"
        )
        resp = await client.get(url)
        if resp.status_code == 200:
            body = resp.json()
            if isinstance(body, list) and len(body) > 1 and isinstance(body[1], list):
                for row in body[1]:
                    if row.get("value") is not None:
                        country.applied_tariff_mean_pct = round(float(row["value"]), 2)
                        country.last_updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                        db.commit()
                        return True
    except Exception:
        pass
    return False


async def ingest_comtrade_public_preview(
    db: Session,
    reporter_iso2: str,
    hs_code: str,
    period: str = "2023",
    partner_iso2: str = "WLD",
) -> dict:
    """Fetch UN Comtrade public preview data, store raw JSON snapshot, and append versioned observation."""
    country = db.query(Country).filter(Country.iso2 == reporter_iso2.upper()).first()
    if not country or not country.m49_code:
        return {"status": "skipped", "reason": f"No UN Comtrade M49 mapping for {reporter_iso2}"}

    url = (
        f"https://comtradeapi.un.org/public/v1/preview/C/A/HS"
        f"?reporterCode={comtrade_code(country)}&cmdCode={hs_code}&period={period}"
        f"&partnerCode=0&motCode=0&customsCode=C00&partner2Code=0"
    )
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    try:
        async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
            resp = await client.get(url)
            status_code = resp.status_code
            payload = resp.json() if resp.status_code == 200 else {"error_text": resp.text[:400]}
    except Exception as exc:
        return {"status": "network_unavailable", "error": str(exc)}

    records = payload.get("data", []) if isinstance(payload, dict) else []
    snap = RawIngestionSnapshot(
        id=f"snap_{uuid.uuid4().hex[:10]}",
        provider="UN_COMTRADE_PUBLIC_PREVIEW",
        query_params={"reporter_iso2": reporter_iso2.upper(), "hs_code": hs_code, "period": period},
        http_status=status_code,
        raw_payload={"record_count": len(records), "records": records[:10]},
        records_ingested=0,
    )
    db.add(snap)

    ingested = 0
    if status_code == 200 and records and db.query(HSCode).filter(HSCode.code == hs_code).first():
        # Lookup prior year value for YoY computation
        prev_year = str(int(period) - 1) if period.isdigit() else ""
        prior_obs_map: dict[str, float] = {}
        if prev_year:
            for po in (
                db.query(TradeObservation)
                .filter(
                    TradeObservation.reporter_iso2 == reporter_iso2.upper(),
                    TradeObservation.hs_code == hs_code,
                    TradeObservation.period == prev_year,
                    TradeObservation.is_active.is_(True),
                )
                .all()
            ):
                prior_obs_map[po.flow] = po.trade_value_usd

        for rec in records:
            flow_code = rec.get("flowCode")
            flow_name = "IMPORT" if flow_code == "M" else ("EXPORT" if flow_code == "X" else None)
            if not flow_name:
                continue
            val = float(rec.get("primaryValue") or 0.0)
            net_w = float(rec.get("netWgt") or 0.0)
            qty = float(rec.get("qty") or net_w or 0.0)
            if val <= 0:
                continue

            prior_val = prior_obs_map.get(flow_name)
            yoy_pct = round(((val - prior_val) / prior_val) * 100.0, 1) if prior_val and prior_val > 0 else 0.0

            prev_active = (
                db.query(TradeObservation)
                .filter(
                    TradeObservation.reporter_iso2 == reporter_iso2.upper(),
                    TradeObservation.partner_iso2 == partner_iso2,
                    TradeObservation.flow == flow_name,
                    TradeObservation.hs_code == hs_code,
                    TradeObservation.period == period,
                    TradeObservation.is_active.is_(True),
                )
                .all()
            )
            next_version = max((p.version for p in prev_active), default=0) + 1
            for p in prev_active:
                p.is_active = False

            db.add(
                TradeObservation(
                    reporter_iso2=reporter_iso2.upper(),
                    partner_iso2=partner_iso2,
                    flow=flow_name,
                    hs_code=hs_code,
                    classification_version="HS2022",
                    period=period,
                    trade_value_usd=val,
                    net_weight_kg=net_w,
                    quantity=qty,
                    quantity_unit="kg" if net_w > 0 and qty == net_w else "u",
                    yoy_growth_pct=yoy_pct,
                    version=next_version,
                    is_active=True,
                    data_status="LIVE_INGESTED_OFFICIAL",
                    source="UN_COMTRADE_PUBLIC_PREVIEW",
                    source_updated_at=now_iso,
                )
            )
            ingested += 1

    snap.records_ingested = ingested
    db.commit()
    return {
        "status": "completed" if ingested > 0 else "snapshot_stored_no_matching_records",
        "snapshot_id": snap.id,
        "http_status": status_code,
        "records_ingested": ingested,
        "retrieved_at": now_iso,
    }


DEFAULT_TOP_IMPORTERS = ["US", "DE", "GB", "AE", "JP", "SG", "AU", "FR", "NL", "BR"]


async def ensure_trade_coverage_on_demand(
    db: Session,
    hs_code: str,
    origin_iso2: str,
    dest_iso2: str | None = None,
    force_refresh: bool = False,
    existing_job: IngestionJob | None = None,
) -> dict:
    """Ensure live UN Comtrade & tariff data is present for an HS code + country pair, fetching if missing or forced."""
    origin = origin_iso2.upper()
    targets = [dest_iso2.upper()] if dest_iso2 else list(DEFAULT_TOP_IMPORTERS)
    if origin not in targets:
        targets = [origin] + targets

    existing_count = (
        db.query(TradeObservation)
        .filter(
            TradeObservation.hs_code == hs_code,
            TradeObservation.is_active.is_(True),
        )
        .count()
    )
    latest_updated = (
        db.query(func.max(TradeObservation.source_updated_at))
        .filter(
            TradeObservation.hs_code == hs_code,
            TradeObservation.is_active.is_(True),
        )
        .scalar()
    )

    if existing_count >= 5 and not force_refresh and not dest_iso2:
        if existing_job is not None:
            existing_job.status = "completed"
            existing_job.records_ingested = 0
            existing_job.finished_at = datetime.now(timezone.utc)
            db.commit()
        return {
            "hs_code": hs_code,
            "freshness_status": "cached_fresh",
            "existing_observations": existing_count,
            "last_updated": latest_updated,
            "records_ingested": 0,
            "tariffs_refreshed": 0,
        }

    total_ingested = 0
    tariffs_refreshed = 0
    providers_called = 0
    if existing_job is not None:
        job = existing_job
        job.status = "running"
        job.attempts = max(1, (job.attempts or 0) + 1)
    else:
        job = IngestionJob(
            id=f"job_{uuid.uuid4().hex[:8]}",
            hs_code=hs_code,
            origin_iso2=origin,
            destination_iso2=dest_iso2.upper() if dest_iso2 else "ALL",
            status="running",
            attempts=1,
        )
        db.add(job)
    db.commit()

    if settings.enable_live_external_fetch:
        try:
            async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as wb_client:
                for iso in targets[:4]:
                    if await _refresh_world_bank_tariff_for_country(wb_client, db, iso):
                        tariffs_refreshed += 1

            periods_to_fetch = ["2024", "2023"]
            for iso in targets[:6]:
                has_recent = (
                    db.query(TradeObservation)
                    .filter(
                        TradeObservation.reporter_iso2 == iso,
                        TradeObservation.hs_code == hs_code,
                        TradeObservation.is_active.is_(True),
                    )
                    .count()
                )
                if has_recent > 0 and not force_refresh:
                    continue
                for period in periods_to_fetch:
                    providers_called += 1
                    res = await ingest_comtrade_public_preview(db, iso, hs_code, period=period)
                    total_ingested += int(res.get("records_ingested", 0))
            job.status = "completed"
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)[:300]
    else:
        job.status = "completed"

    job.records_ingested = total_ingested
    job.finished_at = datetime.now(timezone.utc)
    db.commit()

    new_count = (
        db.query(TradeObservation)
        .filter(TradeObservation.hs_code == hs_code, TradeObservation.is_active.is_(True))
        .count()
    )
    new_updated = (
        db.query(func.max(TradeObservation.source_updated_at))
        .filter(TradeObservation.hs_code == hs_code, TradeObservation.is_active.is_(True))
        .scalar()
    )
    return {
        "hs_code": hs_code,
        "freshness_status": "refreshed_live" if total_ingested > 0 else ("cached_fresh" if new_count > 0 else "no_comtrade_flow"),
        "existing_observations": new_count,
        "last_updated": new_updated or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "records_ingested": total_ingested,
        "tariffs_refreshed": tariffs_refreshed,
        "providers_called": providers_called,
    }


async def prefetch_portfolio_hs_codes(db: Session, limit_hs: int = 4) -> dict:
    """Background prefetch for active organizations' portfolio HS codes across top destinations."""
    companies = db.query(Company).all()
    hs_set: list[str] = []
    for c in companies:
        if c.default_hs_code and c.default_hs_code not in hs_set:
            hs_set.append(c.default_hs_code)
        for h in c.hs_codes or []:
            if h not in hs_set:
                hs_set.append(h)
    processed = []
    for code in hs_set[:limit_hs]:
        res = await ensure_trade_coverage_on_demand(db, code, "IN", force_refresh=False)
        processed.append({"hs_code": code, "ingested": res.get("records_ingested", 0)})
    return {"prefetched": processed}


# UN Comtrade uses its own reporter codes for a few economies (verified against the live API:
# India 356 and USA 841/840 return no data, 699 and 842 do). Country.m49_code holds ISO numeric.
COMTRADE_CODE_OVERRIDES = {"IN": "699", "US": "842", "IT": "381", "TW": "490"}


def comtrade_code(country: "Country") -> int:
    return int(COMTRADE_CODE_OVERRIDES.get(country.iso2, country.m49_code))


async def ensure_bilateral_flows(
    db: Session,
    origin_iso2: str,
    hs_code: str,
    period: str,
    destinations: list[str],
    max_new_fetches: int = 30,
) -> dict:
    """Fetch reported origin->destination flows from UN Comtrade for destinations not yet stored.

    A reported absence of trade is stored with has_trade=False so it is not refetched. Failures are
    returned (not raised) so callers can tell the user the origin-specific data is incomplete.
    """
    import asyncio

    from app.db.models import BilateralTradeFlow

    origin = origin_iso2.upper()
    origin_c = db.query(Country).filter(Country.iso2 == origin).first()
    if not settings.enable_live_external_fetch or not origin_c or not origin_c.m49_code:
        return {"fetched": 0, "failed": 0, "skipped_reason": "live fetch disabled or origin has no M49 code"}

    have = {
        r[0]
        for r in db.query(BilateralTradeFlow.reporter_iso2).filter(
            BilateralTradeFlow.partner_iso2 == origin,
            BilateralTradeFlow.hs_code == hs_code,
            BilateralTradeFlow.period == period,
            BilateralTradeFlow.is_active.is_(True),
        )
    }
    m49 = {c.iso2: c.m49_code for c in db.query(Country).filter(Country.iso2.in_(destinations)) if c.m49_code}
    comtrade_code_by_iso = {c.iso2: comtrade_code(c) for c in db.query(Country).filter(Country.iso2.in_(destinations)) if c.m49_code}
    todo = [d for d in destinations if d not in have and d != origin and d in m49][:max_new_fetches]
    if not todo:
        return {"fetched": 0, "failed": 0}

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    async def one(client: httpx.AsyncClient, dest: str):
        """Comtrade's keyless preview allows ~1 call per 3s: go sequentially and retry on 429."""
        url = (
            "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
            f"?reporterCode={comtrade_code_by_iso[dest]}&partnerCode={comtrade_code(origin_c)}&cmdCode={hs_code}"
            f"&period={period}&flowCode=M&motCode=0&customsCode=C00&partner2Code=0"
        )
        for _ in range(4):
            try:
                resp = await client.get(url)
            except Exception:
                await asyncio.sleep(2.0)
                continue
            if resp.status_code == 200:
                await asyncio.sleep(1.6)
                return dest, resp.json().get("data", [])
            if resp.status_code == 429:
                await asyncio.sleep(3.2)
                continue
            return dest, None
        return dest, None

    results = []
    async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
        for d in todo:
            results.append(await one(client, d))

    fetched = failed = unreported = 0
    for dest, recs in results:
        if recs is None:
            failed += 1
            continue
        val = sum(float(r.get("primaryValue") or 0.0) for r in recs)
        if not recs:
            # An empty answer is only evidence of "no trade" when the destination demonstrably
            # reported imports of this product for the period; otherwise it is simply unreported.
            reported = (
                db.query(TradeObservation.id)
                .filter(
                    TradeObservation.reporter_iso2 == dest,
                    TradeObservation.hs_code == hs_code,
                    TradeObservation.flow == "IMPORT",
                    TradeObservation.period == period,
                    TradeObservation.is_active.is_(True),
                )
                .first()
            )
            if not reported:
                unreported += 1
                continue
        db.add(
            BilateralTradeFlow(
                reporter_iso2=dest, partner_iso2=origin, hs_code=hs_code, period=period,
                trade_value_usd=val, has_trade=val > 0,
                net_weight_kg=sum(float(r.get("netWgt") or 0.0) for r in recs),
                quantity=sum(float(r.get("qty") or 0.0) for r in recs),
                retrieved_at=now_iso,
            )
        )
        fetched += 1
    db.commit()
    return {"fetched": fetched, "failed": failed, "unreported": unreported}
