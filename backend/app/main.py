from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api.v1.routes import router as v1_router
from app.core.config import settings
from app.db.database import Base, SessionLocal, engine, get_db
from app.db.models import Country, HSCode, TradeObservation
from app.db.seed import seed_database
from app.schemas.trade import HealthResponse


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
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router, prefix=settings.api_v1_prefix)


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health(db: Session = Depends(get_db)):
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        seeded_countries=db.query(Country).count(),
        seeded_hs_codes=db.query(HSCode).count(),
        seeded_observations=db.query(TradeObservation).count(),
    )
