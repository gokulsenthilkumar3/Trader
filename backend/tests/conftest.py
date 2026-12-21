from datetime import datetime, timezone
import os
import tempfile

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
    settings.auth_mode = "demo_headers"  # tests use demo headers unless a test opts into jwt_strict
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    db = Session()
    try:
        now = datetime.now(timezone.utc)
        db.add_all([
            Country(iso2="IN", iso3="IND", m49_code="699", name="India", flag_emoji="🇮🇳", region="South Asia", currency="INR", fx_to_usd=0.0118, standard_vat_pct=18.0, applied_tariff_mean_pct=17.0, import_gdp_pct=24.0, ease_of_entry_score=74.0, customs_disclosure_policy="restricted_s135aa", last_updated="2026-12-18"),
            Country(iso2="GB", iso3="GBR", m49_code="826", name="United Kingdom", flag_emoji="🇬🇧", region="Europe & Central Asia", currency="GBP", fx_to_usd=1.27, standard_vat_pct=20.0, applied_tariff_mean_pct=3.8, import_gdp_pct=76.0, ease_of_entry_score=89.0, last_updated="2026-12-18"),
            Country(iso2="DE", iso3="DEU", m49_code="276", name="Germany", flag_emoji="🇩🇪", region="Europe & Central Asia", currency="EUR", fx_to_usd=1.08, standard_vat_pct=19.0, applied_tariff_mean_pct=5.1, import_gdp_pct=58.0, ease_of_entry_score=86.0, last_updated="2026-12-18"),
            Country(iso2="AE", iso3="ARE", m49_code="784", name="United Arab Emirates", flag_emoji="🇦🇪", region="Middle East & North Africa", currency="AED", fx_to_usd=0.272, standard_vat_pct=5.0, applied_tariff_mean_pct=4.8, import_gdp_pct=88.0, is_reexport_hub=True, ease_of_entry_score=91.0, last_updated="2026-12-18"),
            Country(iso2="US", iso3="USA", m49_code="842", name="United States", flag_emoji="🇺🇸", region="North America", currency="USD", fx_to_usd=1.0, standard_vat_pct=0.0, applied_tariff_mean_pct=3.3, import_gdp_pct=62.0, customs_disclosure_policy="open_manifest", ease_of_entry_score=85.0, last_updated="2026-12-18"),
        ])
        db.add_all([
            HSCode(code="850152", chapter="85", chapter_title="Electrical machinery", heading="8501", title="AC electric motors, multi-phase, >750W to 75kW", sector="Electrical Machinery & Electronics", default_unit="u", india_export_strength_score=84.0),
            HSCode(code="720851", chapter="72", chapter_title="Iron and steel", heading="7208", title="Flat-rolled iron or non-alloy steel, >10mm", sector="Iron & Steel (CBAM)", default_unit="kg", cbam_covered=True, cbam_default_intensity_tco2_per_ton=2.35, india_export_strength_score=78.0),
        ])
        db.add_all([
            FxRate(currency="USD", rate_from_usd=1.0, fetched_at=now),
            FxRate(currency="INR", rate_from_usd=84.75, fetched_at=now),
            FxRate(currency="EUR", rate_from_usd=0.926, fetched_at=now),
            FxRate(currency="GBP", rate_from_usd=0.787, fetched_at=now),
            FxRate(currency="FOK", rate_from_usd=7.0, fetched_at=now),
            FxRate(currency="KID", rate_from_usd=1.5, fetched_at=now),
            FxRate(currency="XDR", rate_from_usd=0.75, fetched_at=now),
        ])
        db.add_all([
            PlatformRole(id="exporter", label="Exporter", perspective_code="exporter", description="Exporter view"),
            PlatformRole(id="importer", label="Importer", perspective_code="importer", description="Importer view"),
        ])
        db.add_all([
            TradeAgreement(id="IN_UK_CETA", name="India-UK CETA", exporter_iso2="IN", partner_iso2_list=["GB"], status="in_force", effective_date="2026-07-15"),
            TradeAgreement(id="IN_EU_FTA", name="India-EU FTA", exporter_iso2="IN", partner_iso2_list=["DE"], status="signed_pending_ratification", effective_date="2026-12-16"),
        ])
        db.add_all([
            TariffRate(exporter_iso2="IN", importer_iso2="GB", hs_code="850152", agreement_id="IN_UK_CETA", mfn_duty_pct=2.7, preferential_duty_pct=0.0, eligibility_status="eligible_with_coo", data_status="LIVE_INGESTED_OFFICIAL", retrieved_at="2026-12-18"),
            TariffRate(exporter_iso2="IN", importer_iso2="DE", hs_code="850152", agreement_id="IN_EU_FTA", mfn_duty_pct=2.7, preferential_duty_pct=0.0, eligibility_status="pending_fta_ratification", data_status="LIVE_INGESTED_OFFICIAL", retrieved_at="2026-12-18"),
        ])
        db.add_all([
            TradeObservation(reporter_iso2="GB", partner_iso2="WLD", flow="IMPORT", hs_code="850152", period="2023", trade_value_usd=480_000_000, net_weight_kg=40_000_000, quantity=2_000_000, yoy_growth_pct=11.0, import_dependency_pct=76.0, supplier_concentration_hhi=0.38, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
            TradeObservation(reporter_iso2="DE", partner_iso2="WLD", flow="IMPORT", hs_code="850152", period="2023", trade_value_usd=1_350_000_000, net_weight_kg=110_000_000, quantity=6_000_000, yoy_growth_pct=10.5, import_dependency_pct=68.0, supplier_concentration_hhi=0.25, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
            TradeObservation(reporter_iso2="AE", partner_iso2="WLD", flow="IMPORT", hs_code="850152", period="2023", trade_value_usd=310_000_000, net_weight_kg=25_000_000, quantity=1_500_000, yoy_growth_pct=8.2, import_dependency_pct=88.0, supplier_concentration_hhi=0.36, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
            TradeObservation(reporter_iso2="US", partner_iso2="WLD", flow="IMPORT", hs_code="850152", period="2023", trade_value_usd=2_500_000_000, net_weight_kg=200_000_000, quantity=11_000_000, yoy_growth_pct=12.4, import_dependency_pct=66.0, supplier_concentration_hhi=0.35, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
            TradeObservation(reporter_iso2="IN", partner_iso2="WLD", flow="EXPORT", hs_code="850152", period="2023", trade_value_usd=610_000_000, net_weight_kg=50_000_000, quantity=3_900_000, yoy_growth_pct=17.5, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
            TradeObservation(reporter_iso2="DE", partner_iso2="WLD", flow="EXPORT", hs_code="850152", period="2023", trade_value_usd=2_100_000_000, net_weight_kg=140_000_000, quantity=7_500_000, yoy_growth_pct=3.1, data_status="LIVE_INGESTED_OFFICIAL", source="UN_COMTRADE_API", source_updated_at="2026-12-18"),
        ])
        db.add_all([
            Company(id="comp_in_kovai_motors", tenant_id="comp_in_kovai_motors", name="Kovai Precision Drives Pvt Ltd", country_iso2="IN", role="exporter", hs_codes=["850152"], certifications=["ISO 9001", "CE"], last_updated="2026-12-18"),
            Company(id="comp_gb_midlands_eng", tenant_id="comp_gb_midlands_eng", name="Midlands Motion & Gear Ltd", country_iso2="GB", role="importer", hs_codes=["850152"], certifications=["UKCA", "ISO 9001"], last_updated="2026-12-18"),
            Company(id="comp_de_rhein_ind", tenant_id="comp_de_rhein_ind", name="RheinWerk GmbH", country_iso2="DE", role="importer", hs_codes=["850152"], certifications=["CE", "ISO 9001"], last_updated="2026-12-18"),
        ])
        db.add(Product(id="prod_kovai", company_id="comp_in_kovai_motors", name="7.5kW IE3 Motor", hs_code="850152", origin_iso2="IN", unit_price_usd=138.0, unit_weight_kg=42.0))
        db.add_all([
            MarketplaceListing(id="lst_1", tenant_id="comp_in_kovai_motors", company_id="comp_in_kovai_motors", listing_type="offer", category="physical_goods", subcategory="machinery", title="IE3 Motors", hs_code="850152", price_usd=138.0, origin_iso2="IN", buyer_countries=["GB"]),
            MarketplaceListing(id="lst_2", tenant_id="comp_in_kovai_motors", company_id="comp_in_kovai_motors", listing_type="offer", category="digital_exports", subcategory="saas", title="CBAM SaaS", price_usd=950.0, origin_iso2="IN", buyer_countries=["DE"]),
            MarketplaceListing(id="lst_3", tenant_id="comp_in_kovai_motors", company_id="comp_in_kovai_motors", listing_type="offer", category="services", subcategory="it", title="SAP Customs API", price_usd=4500.0, origin_iso2="IN", buyer_countries=["GB"]),
        ])
        db.add(RFQ(id="rfq_gb_motors_01", tenant_id="comp_gb_midlands_eng", buyer_company_id="comp_gb_midlands_eng", hs_code="850152", title="1200 Motors", destination_iso2="GB", quantity=1200, target_unit_price_usd=162.0, required_certifications=["CE", "ISO 9001"]))
        db.add(Quotation(id="quote_1", tenant_id="comp_in_kovai_motors", rfq_id="rfq_gb_motors_01", supplier_company_id="comp_in_kovai_motors", quoted_unit_price_usd=170.0, confidential_floor_price_usd=150.0))
        db.add(TradeOrder(id="po_1", tenant_id="comp_gb_midlands_eng", rfq_id="rfq_gb_motors_01", buyer_company_id="comp_gb_midlands_eng", supplier_company_id="comp_in_kovai_motors", hs_code="850152", destination_iso2="GB", quantity=500, agreed_unit_price_usd=166.0, total_contract_value_usd=83000.0, status="coo_in_progress", order_month="2026-12"))
        db.add(CountryNote(id="n1", country_iso2="GB", kind="news", title="UK CETA", summary="0% tariff active", published_at="2026-07-15"))
        db.add_all([
            DataSource(id="UN_COMTRADE_API", name="UN Comtrade Official Trade Statistics", source_type="trade_flows", license="UN Comtrade Terms", retrieved_at="2026-12-18", status="official"),
            DataSource(id="WTO_INDIA_FTA_SCHEDULES", name="WTO / DGFT India FTA & MFN Tariff Schedules", source_type="tariffs", license="WTO Open Access", retrieved_at="2026-12-18", status="official"),
            DataSource(id="TRADEBRIDGE_FREIGHT_BENCHMARK", name="Global Sea & Air Freight Index", source_type="freight", license="Benchmark", retrieved_at="2026-12-18", status="reference"),
        ])
        db.add(FreightLane(id="lane_in_gb_fcl", origin_iso2="IN", destination_iso2="GB", mode="SEA_FCL", rate_per_kg_usd=0.22, min_charge_usd=420.0, transit_days="18-24 days", source_id="TRADEBRIDGE_FREIGHT_BENCHMARK", updated_at="2026-12-18"))
        db.add_all([
            TradeScheme(id="sch_1", country_iso2="IN", hs_chapter="85", perspective="exporter", kind="scheme", title="RoDTEP Remission", summary="Duty remission on FOB", benefit_value="2.1% FOB"),
            TradeScheme(id="sch_2", country_iso2="US", hs_chapter="85", perspective="exporter", kind="problem", title="ISF 10+2 Hold", summary="24h pre-arrival filing", benefit_value="$5k risk"),
        ])
        db.commit()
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

    rate_limiter._hits.clear()
    yield
