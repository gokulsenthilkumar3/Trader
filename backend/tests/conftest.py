from datetime import datetime, timezone
import os
import tempfile

# Before any app import: starting the app opens its default database, which must never be a developer's real one.
_scratch = tempfile.TemporaryDirectory(prefix="tradebridge_tests_", ignore_cleanup_errors=True)
os.environ["TRADEBRIDGE_DATABASE_URL"] = "sqlite:///" + os.path.join(_scratch.name, "app.db").replace("\\", "/")
os.environ["TRADEBRIDGE_DOCUMENT_STORAGE_DIR"] = os.path.join(_scratch.name, "documents")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base, get_db
from app.db.models import (
    Company,
    Country,
    CountryNote,
    DataSource,
    FreightLane,
    FxRate,
    HSCode,
    MarketplaceListing,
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
)
from app.core.config import settings
from app.main import app


@pytest.fixture(scope="session")
def test_db_engine():
    settings.enable_live_external_fetch = False
    settings.background_delivery = False
    settings.alert_check_minutes = 0  # the background sweep would use the real database, not the test one
    settings.auth_mode = "demo_headers"  # tests use demo headers unless a test opts into jwt_strict
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    db = Session()
    try:
        from scripts.e2e_seed import seed_reference_data

        seed_reference_data(db)
    finally:
        db.close()

    def override_get_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    yield engine
    app.dependency_overrides.clear()
    engine.dispose()
    if os.path.exists(path):
        os.remove(path)


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    from app.main import rate_limiter
    from app.services.job_queue import invalidate_trade_caches

    rate_limiter._hits.clear()
    invalidate_trade_caches()  # a response cached by one test must not answer another
    yield
