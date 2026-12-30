import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import logging
from pathlib import Path
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import PlainTextResponse
from sqlalchemy import Engine, func, inspect, text
from sqlalchemy.orm import Session

from app.api.v1.routes import router as v1_router
from app.api.v1.workflow import router as workflow_router
from app.core.config import settings
from app.core.security import InMemoryRateLimiter
from app.db.database import Base, SessionLocal, engine, get_db
from app.db.models import (
    Country,
    HSCode,
    IngestionJob,
    MarketplaceListing,
    RFQ,
    RawIngestionSnapshot,
    TradeObservation,
    TradeOrder,
)
from app.schemas.trade import HealthResponse
from app.services.alerts import sweep as sweep_alerts
from app.services.cache_service import cache_service
from app.services.external_data import prefetch_portfolio_hs_codes
from app.services.metrics_service import metrics_registry
from app.services.scheduled_reports import run_due as run_due_digests
from app.services.storage_service import storage_health
from app.services.webhook_service import deliver_due

logger = logging.getLogger("tradebridge.api")

rate_limiter = InMemoryRateLimiter(max_per_minute=settings.rate_limit_per_minute, heavy_per_minute=max(10, settings.rate_limit_per_minute // 4))


async def _background_prefetch_worker() -> None:
    await asyncio.sleep(3)
    while True:
        try:
            if settings.enable_live_external_fetch:
                db = SessionLocal()
                try:
                    await prefetch_portfolio_hs_codes(db, limit_hs=4)
                finally:
                    db.close()
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(3600)


async def _background_alert_worker() -> None:
    """Re-check alert rules on a schedule, so alerts arrive while nobody is signed in."""
    interval = timedelta(minutes=settings.alert_check_minutes)
    await asyncio.sleep(30)
    while True:
        try:
            result = await asyncio.to_thread(sweep_alerts, SessionLocal, interval)
            if result["checked"] or result["failed"]:
                logger.info(json.dumps({"event": "alert_sweep", **result}))
        except Exception:
            logger.exception("Alert sweep failed; retrying at the next interval")
        await asyncio.sleep(min(interval.total_seconds(), 300))  # wake often, but each rule is only due once per interval


async def _background_delivery_worker() -> None:
    """Send queued webhook events and email digests that are due. Each item is claimed, so several API processes can run this."""
    await asyncio.sleep(10)
    while True:
        for name, job in (("webhooks", deliver_due), ("digests", run_due_digests)):
            try:
                await asyncio.to_thread(job, SessionLocal)
            except Exception:
                logger.exception("Background %s failed; retrying shortly", name)
        await asyncio.sleep(20)


def prepare_schema(bind: Engine) -> None:
    """Create the tables of an empty database and record them as up to date, so a later `alembic upgrade head` still works.

    A database that already has a migration version is left to the migrations.
    """
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    tables = set(inspect(bind).get_table_names())
    if "alembic_version" in tables:
        return
    Base.metadata.create_all(bind=bind)
    if not tables:
        script = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "alembic"))
        with bind.begin() as connection:
            MigrationContext.configure(connection).stamp(script, "heads")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure schema tables exist on startup using only live database records."""
    settings.assert_auth_config_safe()
    prepare_schema(engine)
    tasks = [asyncio.create_task(_background_prefetch_worker())]
    if settings.alert_check_minutes > 0:
        tasks.append(asyncio.create_task(_background_alert_worker()))
    if settings.background_delivery:
        tasks.append(asyncio.create_task(_background_delivery_worker()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-User-Id", "X-Org-Id", "X-Role"],
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    wait = rate_limiter.check(request)
    if wait is not None:
        return JSONResponse(status_code=429, headers={"Retry-After": str(wait)},
                            content={"detail": f"Too many requests. Please wait {wait} seconds and try again."})
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    metrics_registry.record_request(request.method, request.url.path, response.status_code, elapsed_ms)
    response.headers["X-Request-Id"] = request_id
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    logger.info(
        json.dumps(
            {
                "event": "http_request",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": elapsed_ms,
            }
        )
    )
    return response


# Primary versioned API (/v1) and root aliases (/products, /countries, /roles, /reports, /marketplace, etc.)
app.include_router(v1_router, prefix=settings.api_v1_prefix)
app.include_router(v1_router, include_in_schema=False)
app.include_router(workflow_router, prefix=settings.api_v1_prefix)


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health(db: Session = Depends(get_db)):
    last_snap = db.query(func.max(RawIngestionSnapshot.retrieved_at)).scalar()
    db_engine = "postgresql" if "postgres" in settings.database_url else "sqlite"
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        api_version="v1",
        db_engine=db_engine,
        countries_count=db.query(Country).count(),
        hs_codes_count=db.query(HSCode).count(),
        observations_count=db.query(TradeObservation)
        .filter(TradeObservation.is_active.is_(True))
        .count(),
        listings_count=db.query(MarketplaceListing).count(),
        orders_count=db.query(TradeOrder).count(),
        pending_orders_count=db.query(TradeOrder)
        .filter(TradeOrder.status != "completed")
        .count(),
        open_rfqs_count=db.query(RFQ).filter(RFQ.status == "open").count(),
        last_ingested_at=last_snap.isoformat() if last_snap else None,
    )


@app.get("/health/live", tags=["System"])
def liveness_check():
    return {"status": "alive", "version": settings.app_version}


@app.get("/metrics", tags=["System"], response_class=PlainTextResponse)
def prometheus_metrics(db: Session = Depends(get_db)):
    return PlainTextResponse(
        content=metrics_registry.render_prometheus(db),
        media_type="text/plain; version=0.0.4",
    )


@app.get("/health/ready", tags=["System"])
def readiness_check(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    jobs_total = db.query(IngestionJob).count() if db_ok else 0
    jobs_pending = (
        db.query(IngestionJob).filter(IngestionJob.status.in_(["pending", "running"])).count()
        if db_ok
        else 0
    )
    jobs_failed = db.query(IngestionJob).filter(IngestionJob.status == "failed").count() if db_ok else 0
    return {
        "status": "ready" if db_ok else "degraded",
        "database": {
            "connected": db_ok,
            "engine": "postgresql" if "postgres" in settings.database_url else "sqlite",
        },
        "cache": cache_service.status(),
        "storage": storage_health(),
        "ingestion_jobs": {
            "total": jobs_total,
            "active": jobs_pending,
            "failed": jobs_failed,
        },
        "auth_mode": settings.auth_mode,
    }
