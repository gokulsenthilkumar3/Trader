import json
import uuid

from app.db.database import SessionLocal
from app.db.models import IngestionJob
from app.services.cache_service import cache_service
from app.services.external_data import ensure_trade_coverage_on_demand

QUEUE_KEY = "tradebridge:ingestion_queue"


def invalidate_trade_caches(hs_code: str | None = None) -> int:
    cleared = 0
    if hs_code:
        cleared += cache_service.invalidate_prefix(f"opp:{hs_code}:")
        cleared += cache_service.invalidate_prefix(f"tariff:{hs_code}:")
        cleared += cache_service.invalidate_prefix(f"rep:")
    else:
        cleared += cache_service.invalidate_prefix("opp:")
        cleared += cache_service.invalidate_prefix("tariff:")
        cleared += cache_service.invalidate_prefix("rep:")
    return cleared


def create_pending_ingestion_job(
    db,
    *,
    hs_code: str,
    origin_iso2: str,
    dest_iso2: str | None = None,
    force_refresh: bool = False,
) -> tuple[IngestionJob, str]:
    """Create a durable IngestionJob row and dispatch payload to Redis queue when available."""
    job = IngestionJob(
        id=f"job_{uuid.uuid4().hex[:8]}",
        hs_code=hs_code,
        origin_iso2=origin_iso2.upper(),
        destination_iso2=dest_iso2.upper() if dest_iso2 else "ALL",
        status="pending",
        attempts=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    dispatch_mode = "in_process_async"
    client = cache_service._get_redis_client()
    if client is not None:
        try:
            payload = json.dumps(
                {
                    "job_id": job.id,
                    "hs_code": hs_code,
                    "origin_iso2": origin_iso2.upper(),
                    "dest_iso2": dest_iso2,
                    "force_refresh": force_refresh,
                }
            )
            client.rpush(QUEUE_KEY, payload)
            dispatch_mode = "redis_queue"
        except Exception:
            dispatch_mode = "in_process_async"
    return job, dispatch_mode


async def execute_ingestion_job(
    job_id: str,
    *,
    force_refresh: bool = False,
) -> dict:
    """Execute a queued IngestionJob inside an isolated DB session and invalidate caches."""
    db = SessionLocal()
    try:
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        if not job:
            return {"job_id": job_id, "status": "not_found"}
        dest = None if job.destination_iso2 in {"", "ALL"} else job.destination_iso2
        res = await ensure_trade_coverage_on_demand(
            db,
            hs_code=job.hs_code,
            origin_iso2=job.origin_iso2,
            dest_iso2=dest,
            force_refresh=force_refresh,
            existing_job=job,
        )
        invalidate_trade_caches(job.hs_code)
        return {"job_id": job.id, "status": job.status, "result": res}
    finally:
        db.close()
