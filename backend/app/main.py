from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api.v1.routes import router as v1_router
from app.core.config import settings
from app.core.security import InMemoryRateLimiter
from app.db.database import Base, SessionLocal, engine, get_db
from app.db.models import Country, HSCode, TradeObservation
from app.db.seed import seed_database
from app.schemas.trade import HealthResponse

rate_limiter = InMemoryRateLimiter(max_per_minute=settings.rate_limit_per_minute)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure tables exist and seed reference datasets on startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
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


app.include_router(v1_router, prefix=settings.api_v1_prefix)


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health(db: Session = Depends(get_db)):
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        seeded_countries=db.query(Country).count(),
        seeded_hs_codes=db.query(HSCode).count(),
        seeded_observations=db.query(TradeObservation).filter(TradeObservation.is_active.is_(True)).count(),
    )
