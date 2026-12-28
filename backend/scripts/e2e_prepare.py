"""Create a fresh database for the end-to-end suite: schema, the small reference dataset, and one verified exporter login.

    TRADEBRIDGE_DATABASE_URL=sqlite:///./e2e.db TRADEBRIDGE_DEMO_PASSWORD=... uv run python -m scripts.e2e_prepare
"""
from datetime import datetime, timezone
import os
import sys

from app.core.security import hash_password
from app.db.database import Base, SessionLocal, engine
from app.db.models import Company, Country, DataSource, OrganizationUser
from scripts.e2e_seed import seed_reference_data


def main() -> None:
    password = os.environ.get("TRADEBRIDGE_DEMO_PASSWORD")
    if not password:
        sys.exit("Set TRADEBRIDGE_DEMO_PASSWORD (10+ characters, mixed classes) for the e2e login.")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_reference_data(db)
        db.add(OrganizationUser(
            id="usr_e2e_exporter", email="exporter@kovai.in", full_name="Arjun Kumar", org_id="comp_in_kovai_motors", role="exporter",
            password_hash=hash_password(password), dpdp_consent_at=datetime.now(timezone.utc), is_active=True,
            email_verified_at=datetime.now(timezone.utc),
        ))
        # a second organisation that has not been verified yet, so the KYB upload-and-submit flow can be driven in the browser
        db.add(Company(id="comp_in_newco", tenant_id="comp_in_newco", name="Newco Spices Pvt Ltd", country_iso2="IN", role="exporter", hs_codes=["090411"],
                       certifications=[], last_updated="2026-12-18", verification_status="pending_kyb"))
        db.add(OrganizationUser(
            id="usr_e2e_newco", email="owner@newco.in", full_name="Meera Nair", org_id="comp_in_newco", role="exporter",
            password_hash=hash_password(password), dpdp_consent_at=datetime.now(timezone.utc), is_active=True,
            email_verified_at=datetime.now(timezone.utc),
        ))
        # capital coordinates so the route-options panel works, and the label the UI tests look for
        for iso2, lat, lon in (("IN", 28.6353, 77.225), ("GB", 51.5002, -0.126236), ("DE", 52.5235, 13.4115),
                               ("AE", 24.4764, 54.3705), ("US", 38.8895, -77.032)):
            db.query(Country).filter(Country.iso2 == iso2).update({"latitude": lat, "longitude": lon})
        db.query(DataSource).filter(DataSource.id == "WTO_INDIA_FTA_SCHEDULES").update({"name": "WTO India FTA Schedules"})
        db.commit()
    print("E2E database ready")


if __name__ == "__main__":
    main()
