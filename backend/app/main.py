import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.routes import router as v1_router
from app.core.config import settings
from app.core.security import InMemoryRateLimiter
from app.db.database import Base, SessionLocal, engine, get_db
from app.db.models import (
    Country,
    HSCode,
    MarketplaceListing,
    RFQ,
    RawIngestionSnapshot,
    TradeObservation,
    TradeOrder,
)
from app.schemas.trade import HealthResponse
from app.services.external_data import prefetch_portfolio_hs_codes

rate_limiter = InMemoryRateLimiter(max_per_minute=settings.rate_limit_per_minute)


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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure schema tables exist on startup using only live database records."""
    Base.metadata.create_all(bind=engine)
    prefetch_task = asyncio.create_task(_background_prefetch_worker())
    try:
        yield
    finally:
        prefetch_task.cancel()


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
    rate_limiter.check(request)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# Primary versioned API (/v1) and root aliases (/products, /countries, /roles, /reports, /marketplace, etc.)
app.include_router(v1_router, prefix=settings.api_v1_prefix)
app.include_router(v1_router, include_in_schema=False)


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
