from datetime import datetime, timezone
import uuid

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Country, HSCode, RawIngestionSnapshot, TradeObservation


async def fetch_live_external_status() -> dict:
    """Probe public trade APIs (WITS UNCTAD TRAINS, WTO, UN Comtrade public preview) non-destructively."""
    if not settings.enable_live_external_fetch:
        return {"live_fetch_enabled": False, "providers": {}}

    providers = {
        "world_bank_wits_trains": {
            "url": "https://wits.worldbank.org/API/V1/SDMX/V21/datasource/TRN/reporter/IND/partner/000/product/850152/year/2022/datatype/reported?format=JSON",
            "license": "Free & unlimited with WITS registration",
        },
        "wto_api_portal": {
            "url": "https://apiportal.wto.org/",
            "license": "100% free public API key (~10 req/s)",
        },
        "un_comtrade_public_preview": {
            "url": "https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=699&cmdCode=850152&period=2023",
            "license": "500 records/call preview (Internal Use); commercial SaaS requires Pro 2 ($12k/yr)",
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
                    "note": "Connectivity check only — does not imply verified live data in DB.",
                }
            except Exception as exc:  # pragma: no cover - network dependent
                results[key] = {
                    "reachable": False,
                    "error": str(exc),
                    "license": meta["license"],
                }
    return {"live_fetch_enabled": True, "providers": results}


async def ingest_comtrade_public_preview(
    db: Session,
    reporter_iso2: str,
    hs_code: str,
    period: str = "2024",
    partner_iso2: str = "WLD",
) -> dict:
    """Fetch UN Comtrade public preview data, store raw JSON snapshot, and append versioned observation."""
    iso_to_comtrade_code = {
        "IN": "699",
        "DE": "276",
        "GB": "826",
        "US": "842",
        "AE": "784",
        "AU": "036",
        "JP": "392",
        "BR": "076",
        "VN": "704",
        "CN": "156",
    }
    rep_code = iso_to_comtrade_code.get(reporter_iso2.upper())
    if not rep_code:
        return {"status": "skipped", "reason": f"No UN Comtrade M49 mapping for {reporter_iso2}"}

    url = (
        f"https://comtradeapi.un.org/public/v1/preview/C/A/HS"
        f"?reporterCode={rep_code}&cmdCode={hs_code}&period={period}&partnerCode=0"
    )
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    try:
        async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
            resp = await client.get(url)
            status_code = resp.status_code
            payload = resp.json() if resp.status_code == 200 else {"error_text": resp.text[:400]}
    except Exception as exc:  # pragma: no cover
        return {"status": "network_unavailable", "error": str(exc)}

    records = payload.get("data", []) if isinstance(payload, dict) else []
    snap = RawIngestionSnapshot(
        id=f"snap_{uuid.uuid4().hex[:10]}",
        provider="UN_COMTRADE_PUBLIC_PREVIEW",
        query_params={"reporter_iso2": reporter_iso2.upper(), "hs_code": hs_code, "period": period},
        http_status=status_code,
        raw_payload={"record_count": len(records), "sample": records[:5]},
        records_ingested=0,
    )
    db.add(snap)

    ingested = 0
    if status_code == 200 and records and db.query(Country).filter(Country.iso2 == reporter_iso2.upper()).first() and db.query(HSCode).filter(HSCode.code == hs_code).first():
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

            # Non-destructive versioning: deactivate previous active versions, never overwrite history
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
                    quantity_unit="NUMBER",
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
