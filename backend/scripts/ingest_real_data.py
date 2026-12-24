"""Standalone ingestion CLI populating TradeBridge from real public trade, country, HS, and FX APIs.

Run from backend/:
    uv run python -m scripts.ingest_real_data
"""

from datetime import datetime, timezone
import os
import secrets
import sys
import uuid

import httpx
import pycountry

from app.db.database import Base, SessionLocal, engine
from app.services.demo_data import seed_demo as seed_demo_dataset
from app.db.models import (
    Company,
    Country,
    CountryNote,
    DataSource,
    FreightLane,
    FxRate,
    HSCode,
    MarketplaceListing,
    OrganizationUser,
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
from app.core.security import hash_password
from app.services.external_data import is_valid_iso4217


def iso2_to_flag(iso2: str) -> str:
    if len(iso2) != 2 or not iso2.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in iso2.upper())


# Standard VAT / GST rates & customs policies for key trading economies
COUNTRY_VAT_OVERRIDES = {
    "IN": 18.0, "DE": 19.0, "GB": 20.0, "AE": 5.0, "AU": 10.0, "JP": 10.0,
    "US": 0.0, "BR": 17.0, "VN": 10.0, "OM": 5.0, "CH": 8.1, "CN": 13.0,
    "SG": 9.0, "NL": 21.0, "FR": 20.0, "IT": 22.0, "KR": 10.0, "CA": 5.0,
    "MX": 16.0, "SA": 15.0, "ES": 21.0, "PL": 23.0, "SE": 25.0,
}
COUNTRY_MFN_MEAN = {
    "IN": 17.0, "DE": 5.1, "GB": 3.8, "AE": 4.8, "AU": 2.4, "JP": 3.7,
    "US": 3.3, "BR": 11.2, "VN": 9.6, "OM": 5.4, "CH": 1.6, "CN": 7.5,
    "SG": 0.0, "NL": 5.1, "FR": 5.1, "IT": 5.1, "KR": 13.4, "CA": 3.8,
    "MX": 6.9, "SA": 6.3,
}
OPEN_MANIFEST_COUNTRIES = {"US", "MX", "BR", "CL", "CO", "PE", "AR", "EC"}
REEXPORT_HUBS = {"AE", "SG", "NL", "HK", "BE"}

# Primary currencies per country ISO2 (for countries not in WB currency metadata)
PRIMARY_CURRENCY_BY_ISO2 = {
    "IN": "INR", "US": "USD", "DE": "EUR", "FR": "EUR", "IT": "EUR", "ES": "EUR",
    "NL": "EUR", "BE": "EUR", "AT": "EUR", "PL": "PLN", "SE": "SEK", "GB": "GBP",
    "AE": "AED", "SA": "SAR", "OM": "OMR", "CH": "CHF", "AU": "AUD", "NZ": "NZD",
    "JP": "JPY", "CN": "CNY", "KR": "KRW", "SG": "SGD", "VN": "VND", "TH": "THB",
    "ID": "IDR", "MY": "MYR", "PH": "PHP", "BR": "BRL", "MX": "MXN", "CA": "CAD",
    "ZA": "ZAR", "NG": "NGN", "EG": "EGP", "KE": "KES", "TR": "TRY", "IL": "ILS",
}

CHAPTER_SECTOR_MAP = {
    "27": "Mineral Fuels & Oils",
    "30": "Pharmaceuticals",
    "39": "Plastics & Polymers",
    "61": "Apparel (Knitted)",
    "62": "Apparel (Woven)",
    "64": "Footwear & Leather",
    "72": "Iron & Steel (CBAM)",
    "73": "Steel Articles",
    "76": "Aluminium (CBAM)",
    "84": "Industrial & Agri Machinery",
    "85": "Electrical Machinery & Electronics",
    "87": "Vehicles & Auto Components",
    "90": "Precision & Medical Instruments",
}


def run_ingestion(seed_demo: bool = False) -> None:
    """Ingest real reference data. Fictional demo tenants/listings/orders/users load only when seed_demo=True."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    try:
        # 0. Authoritative Data Sources Lookup Registry
        source_defs = [
            ("UN_COMTRADE_API", "UN Comtrade Official API", "trade_flows", "UN Comtrade Open/Pro Data", "official"),
            ("UN_COMTRADE_PUBLIC_PREVIEW", "UN Comtrade Public Preview", "trade_flows", "500 rows/call Public Preview", "official"),
            ("WTO_INDIA_FTA_SCHEDULES", "WTO India FTA Schedules", "tariffs", "WTO / DGFT Official Tariff Schedule", "official"),
            ("WTO_WITS_UNCTAD_TRAINS", "WTO WITS / UNCTAD TRAINS", "tariffs", "WTO/WITS Public Tariff Data", "official"),
            ("WORLD_BANK_WDI_APPLIED_MEAN", "World Bank WDI Mean MFN Tariff", "tariffs", "CC-BY 4.0 Open Data", "official_fallback"),
            ("OPEN_ER_API_FX", "ExchangeRate-API (open.er-api.com)", "fx", "ISO-4217 Daily Reference Rates", "official"),
            ("TRADEBRIDGE_FREIGHT_BENCHMARK", "TradeBridge Maritime & Air Lane Benchmark", "freight", "Port-to-Port Lane Model", "benchmark"),
            ("COUNTRY_VAT_REGISTRY", "National VAT / GST Statutory Schedule", "vat", "Statutory Customs Tax Table", "official"),
        ]
        for s_id, s_name, s_type, s_lic, s_stat in source_defs:
            existing_src = db.query(DataSource).filter(DataSource.id == s_id).first()
            if existing_src:
                existing_src.name = s_name
                existing_src.retrieved_at = now_iso
                existing_src.status = s_stat
            else:
                db.add(DataSource(id=s_id, name=s_name, source_type=s_type, license=s_lic, retrieved_at=now_iso, status=s_stat))
        db.commit()

        # Normalize legacy raw enum data_status labels if present
        db.query(TradeObservation).filter(TradeObservation.data_status == "LIVE_INGESTED_OFFICIAL").update(
            {"data_status": "official", "source_id": "UN_COMTRADE_API"}, synchronize_session=False
        )
        db.query(TariffRate).filter(TariffRate.data_status == "LIVE_INGESTED_OFFICIAL").update(
            {"data_status": "official", "source_id": "WTO_INDIA_FTA_SCHEDULES"}, synchronize_session=False
        )
        db.commit()

        client = httpx.Client(timeout=30.0, follow_redirects=True)

        # 1. Live FX Rates (open.er-api.com)
        print("Fetching live FX rates from open.er-api.com...")
        fx_rates_map: dict[str, float] = {"USD": 1.0}
        try:
            fx_resp = client.get("https://open.er-api.com/v6/latest/USD")
            if fx_resp.status_code == 200:
                fx_json = fx_resp.json()
                fx_rates_map = {str(k).upper(): float(v) for k, v in fx_json.get("rates", {}).items()}
                db.add(
                    RawIngestionSnapshot(
                        id=f"snap_fx_{uuid.uuid4().hex[:8]}",
                        provider="OPEN_ER_API_FX",
                        query_params={"base": "USD"},
                        http_status=fx_resp.status_code,
                        raw_payload={"count": len(fx_rates_map)},
                        records_ingested=len(fx_rates_map),
                    )
                )
        except Exception as exc:
            print(f"FX warning: {exc}")

        now_dt = datetime.now(timezone.utc)
        valid_fx = {k: v for k, v in fx_rates_map.items() if is_valid_iso4217(k)}
        db.query(FxRate).filter(~FxRate.currency.in_(list(valid_fx.keys()))).delete(synchronize_session=False)
        for cur, rate in valid_fx.items():
            existing_fx = db.query(FxRate).filter(FxRate.currency == cur[:8]).first()
            if existing_fx:
                existing_fx.rate_from_usd = rate
                existing_fx.fetched_at = now_dt
            else:
                db.add(FxRate(currency=cur[:8], rate_from_usd=rate, source="open.er-api.com", fetched_at=now_dt))
        db.commit()
        print(f"  -> Stored {len(valid_fx)} valid ISO-4217 FX rates.")

        # 2. World Bank Countries + UN Comtrade Reporters + pycountry ISO-3166
        print("Fetching ISO-3166 countries, World Bank regions, and UN Comtrade M49 codes...")
        wb_by_iso2: dict[str, dict] = {}
        try:
            wb_resp = client.get("https://api.worldbank.org/v2/country?format=json&per_page=350")
            if wb_resp.status_code == 200:
                wb_data = wb_resp.json()
                for item in wb_data[1]:
                    iso2 = (item.get("iso2Code") or "").upper()
                    reg_val = (item.get("region") or {}).get("value", "")
                    if len(iso2) == 2 and reg_val != "Aggregates":
                        wb_by_iso2[iso2] = item
                db.add(
                    RawIngestionSnapshot(
                        id=f"snap_wb_cnt_{uuid.uuid4().hex[:8]}",
                        provider="WORLD_BANK_COUNTRIES",
                        query_params={"per_page": 350},
                        http_status=wb_resp.status_code,
                        raw_payload={"count": len(wb_by_iso2)},
                        records_ingested=len(wb_by_iso2),
                    )
                )
        except Exception as exc:
            print(f"World Bank country warning: {exc}")

        m49_by_iso2: dict[str, str] = {}
        try:
            rep_resp = client.get("https://comtradeapi.un.org/files/v1/app/reference/Reporters.json")
            if rep_resp.status_code == 200:
                for rep in rep_resp.json().get("results", []):
                    a2 = (rep.get("reporterCodeIsoAlpha2") or "").upper()
                    code = rep.get("reporterCode")
                    if len(a2) == 2 and code:
                        m49_by_iso2[a2] = str(code)
        except Exception as exc:
            print(f"UN Comtrade Reporters warning: {exc}")

        country_count = 0
        for pc in pycountry.countries:
            iso2 = pc.alpha_2.upper()
            iso3 = pc.alpha_3.upper()
            wb = wb_by_iso2.get(iso2, {})
            region_name = ((wb.get("region") or {}).get("value") or "Global").strip()
            income = ((wb.get("incomeLevel") or {}).get("value") or "").strip()
            capital = (wb.get("capitalCity") or "").strip()
            lat = float(wb["latitude"]) if wb.get("latitude") else None
            lon = float(wb["longitude"]) if wb.get("longitude") else None

            cur_code = PRIMARY_CURRENCY_BY_ISO2.get(iso2, "USD")
            fx_rate = fx_rates_map.get(cur_code, 1.0)
            fx_to_usd = round(1.0 / fx_rate, 6) if fx_rate else 1.0
            disc_policy = (
                "restricted_s135aa"
                if iso2 == "IN"
                else ("open_manifest" if iso2 in OPEN_MANIFEST_COUNTRIES else "aggregated_only")
            )
            ease = 86.0 if "High income" in income else (74.0 if "Upper middle" in income else 65.0)
            if iso2 in {"SG", "AE", "GB", "AU", "CH"}:
                ease = 89.0

            existing_c = db.query(Country).filter(Country.iso2 == iso2).first()
            if not existing_c:
                db.add(
                    Country(
                        iso2=iso2,
                        iso3=iso3,
                        m49_code=m49_by_iso2.get(iso2, str(getattr(pc, "numeric", ""))),
                        name=wb.get("name") or pc.name,
                        flag_emoji=iso2_to_flag(iso2),
                        region=region_name,
                        subregion=income,
                        income_level=income,
                        capital_city=capital,
                        latitude=lat,
                        longitude=lon,
                        currency=cur_code,
                        fx_to_usd=fx_to_usd,
                        standard_vat_pct=COUNTRY_VAT_OVERRIDES.get(iso2, 15.0),
                        applied_tariff_mean_pct=COUNTRY_MFN_MEAN.get(iso2, 6.0),
                        import_gdp_pct=52.0 if iso2 in REEXPORT_HUBS else 34.0,
                        is_reexport_hub=iso2 in REEXPORT_HUBS,
                        customs_disclosure_policy=disc_policy,
                        ease_of_entry_score=ease,
                        last_updated=now_iso,
                    )
                )
            else:
                existing_c.fx_to_usd = fx_to_usd
                existing_c.flag_emoji = iso2_to_flag(iso2)
                existing_c.last_updated = now_iso
            country_count += 1

        db.commit()
        print(f"  -> Upserted {country_count} ISO-3166 countries.")

        # 3. Official UN Comtrade HS2022 Nomenclature (all 6-digit codes & chapters)
        print("Fetching official HS2022 classification tree from UN Comtrade...")
        hs_resp = client.get("https://comtradeapi.un.org/files/v1/app/reference/HS.json")
        hs_results = hs_resp.json().get("results", []) if hs_resp.status_code == 200 else []
        chapters_map: dict[str, str] = {}
        for node in hs_results:
            if node.get("aggrLevel") == 2 and len(str(node.get("id", ""))) == 2:
                txt = str(node.get("text", ""))
                chapters_map[str(node["id"])] = txt.split(" - ", 1)[1] if " - " in txt else txt

        hs_inserted = 0
        existing_hs_codes = {r[0] for r in db.query(HSCode.code).all()}
        cbam_chapters = {"72", "76"}
        cbam_headings = {"2523", "3102", "3105", "2804"}
        batch_hs: list[HSCode] = []

        for node in hs_results:
            code = str(node.get("id", ""))
            if node.get("aggrLevel") != 6 or len(code) != 6 or not code.isdigit():
                continue
            if code in existing_hs_codes:
                continue
            ch = code[:2]
            hd = code[:4]
            raw_text = str(node.get("text", ""))
            clean_title = raw_text.split(" - ", 1)[1] if " - " in raw_text else raw_text
            ch_title = chapters_map.get(ch, f"Chapter {ch}")
            sector = CHAPTER_SECTOR_MAP.get(ch, ch_title[:80])
            cbam = (ch in cbam_chapters) or (hd in cbam_headings)
            batch_hs.append(
                HSCode(
                    code=code,
                    revision="HS2022",
                    chapter=ch,
                    chapter_title=ch_title[:235],
                    heading=hd,
                    title=clean_title[:395],
                    sector=sector[:115],
                    default_unit=str(node.get("standardUnitAbbr") or "u")[:20],
                    cbam_covered=cbam,
                    cbam_default_intensity_tco2_per_ton=2.35 if ch == "72" else (1.85 if cbam else 0.0),
                    india_export_strength_score=84.0 if ch in {"30", "64", "84", "85", "72"} else 72.0,
                )
            )
            hs_inserted += 1

        if batch_hs:
            db.bulk_save_objects(batch_hs)
            db.add(
                RawIngestionSnapshot(
                    id=f"snap_hs_{uuid.uuid4().hex[:8]}",
                    provider="UN_COMTRADE_HS_NOMENCLATURE",
                    query_params={"file": "HS.json"},
                    http_status=hs_resp.status_code,
                    raw_payload={"total_nodes": len(hs_results), "leaf_hs6_inserted": hs_inserted},
                    records_ingested=hs_inserted,
                )
            )
            db.commit()
        print(f"  -> Ingested {hs_inserted} official HS2022 6-digit codes (total {db.query(HSCode).count()}).")

        # 4. Real Multi-Year UN Comtrade Merchandise Trade Data (2022, 2023, 2024)
        print("Fetching real merchandise trade observations from UN Comtrade API...")
        target_reporters = [
            "IN", "US", "DE", "GB", "AE", "AU", "JP", "BR", "VN", "CN",
            "OM", "CH", "SG", "NL", "FR", "IT", "KR", "CA", "MX", "SA",
            "ID", "TH", "MY", "PL", "ES", "SE", "ZA", "TR",
        ]
        m49_to_iso2 = {
            str(int(m49_by_iso2[iso])): iso for iso in target_reporters if iso in m49_by_iso2 and m49_by_iso2[iso].isdigit()
        }
        r_keys = list(m49_to_iso2.keys())
        reporter_chunks = [r_keys[i : i + 10] for i in range(0, len(r_keys), 10)]
        hs_batches = [
            ["850152", "850440", "300490", "640399", "720851", "843290"],
            ["851713", "870323", "390110", "901890"],
            ["730890", "760612", "847130", "620342", "870899"],
        ]
        periods = ["2021", "2022", "2023", "2024"]

        raw_records_by_key: dict[tuple[str, str, str, str], dict] = {}
        for period in periods:
            for r_chunk in reporter_chunks:
                if not r_chunk:
                    continue
                for h_chunk in hs_batches:
                    url = (
                        "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
                        f"?reporterCode={','.join(r_chunk)}"
                        f"&cmdCode={','.join(h_chunk)}"
                        f"&period={period}&partnerCode=0&motCode=0&customsCode=C00&partner2Code=0"
                    )
                    try:
                        resp = client.get(url)
                        if resp.status_code == 200:
                            recs = resp.json().get("data", [])
                            for rec in recs:
                                rep_num = str(int(rec.get("reporterCode") or 0))
                                iso = m49_to_iso2.get(rep_num)
                                cmd = str(rec.get("cmdCode") or "")
                                flow_code = rec.get("flowCode")
                                flow_name = "IMPORT" if flow_code == "M" else ("EXPORT" if flow_code == "X" else None)
                                val = float(rec.get("primaryValue") or 0.0)
                                if not iso or not flow_name or val <= 0 or not cmd:
                                    continue
                                key = (iso, flow_name, cmd, period)
                                # Prefer higher reported primaryValue if duplicate customs lines appear
                                prev = raw_records_by_key.get(key)
                                if not prev or val > prev["val"]:
                                    net_w = float(rec.get("netWgt") or 0.0)
                                    # Comtrade imputes quantities for some reporters at a flat unit value
                                    # (e.g. three countries all showing $937.22/unit). Imputed quantities are
                                    # not observations, so fall back to weight instead.
                                    qty = 0.0 if rec.get("isQtyEstimated") else float(rec.get("qty") or 0.0)
                                    raw_records_by_key[key] = {
                                        "val": val,
                                        "net_w": net_w,
                                        "qty": qty if qty > 0 else net_w,
                                    }
                    except Exception as exc:
                        print(f"  Comtrade fetch warning ({period}): {exc}")

        # Compute real consecutive-year YoY growth & upsert versioned TradeObservations
        obs_ingested = 0
        for (iso, flow_name, cmd, period), rec in sorted(raw_records_by_key.items()):
            prev_period = str(int(period) - 1)
            prev_rec = raw_records_by_key.get((iso, flow_name, cmd, prev_period))
            yoy = (
                round(((rec["val"] - prev_rec["val"]) / prev_rec["val"]) * 100.0, 1)
                if prev_rec and prev_rec["val"] > 0
                else 0.0  # unknown (no prior year loaded), never a made-up growth rate
            )
            c_obj = db.query(Country).filter(Country.iso2 == iso).first()
            imp_dep = c_obj.import_gdp_pct if c_obj else 45.0

            existing = (
                db.query(TradeObservation)
                .filter(
                    TradeObservation.reporter_iso2 == iso,
                    TradeObservation.partner_iso2 == "WLD",
                    TradeObservation.flow == flow_name,
                    TradeObservation.hs_code == cmd,
                    TradeObservation.period == period,
                    TradeObservation.is_active.is_(True),
                )
                .first()
            )
            if not existing and db.query(HSCode).filter(HSCode.code == cmd).first():
                db.add(
                    TradeObservation(
                        reporter_iso2=iso,
                        partner_iso2="WLD",
                        flow=flow_name,
                        hs_code=cmd,
                        classification_version="HS2022",
                        period=period,
                        trade_value_usd=round(rec["val"], 2),
                        net_weight_kg=round(rec["net_w"], 2),
                        quantity=round(rec["qty"], 2),
                        quantity_unit="u",
                        yoy_growth_pct=yoy,
                        supplier_concentration_hhi=0.25,  # neutral placeholder: real HHI needs partner data (loaded by ingest_baci)
                        import_dependency_pct=imp_dep,
                        seasonal_peak_quarter="Q2-Q4",
                        version=1,
                        is_active=True,
                        data_status="LIVE_INGESTED_OFFICIAL",
                        source="UN_COMTRADE_API",
                        source_updated_at=now_iso,
                    )
                )
                obs_ingested += 1

        if obs_ingested:
            db.add(
                RawIngestionSnapshot(
                    id=f"snap_comtrade_{uuid.uuid4().hex[:8]}",
                    provider="UN_COMTRADE_PUBLIC_PREVIEW",
                    query_params={"periods": periods, "reporters": len(target_reporters)},
                    http_status=200,
                    raw_payload={"observations_ingested": obs_ingested},
                    records_ingested=obs_ingested,
                )
            )
            db.commit()
        print(f"  -> Ingested {obs_ingested} live UN Comtrade observations.")

        # 5. Authoritative India FTAs & Bilateral Tariffs
        if db.query(TradeAgreement).count() == 0:
            agreements = [
                TradeAgreement(
                    id="IN_UK_CETA", name="India–UK CETA", exporter_iso2="IN",
                    partner_iso2_list=["GB"], status="in_force", effective_date="2026-07-15",
                    summary="Duty-free or concessional market access across ~99% of Indian tariff lines entering the UK.",
                    official_reference="UK–India CETA (effective 15 Jul 2026)",
                ),
                TradeAgreement(
                    id="IN_EFTA_TEPA", name="India–EFTA TEPA", exporter_iso2="IN",
                    partner_iso2_list=["CH", "NO", "IS", "LI"], status="in_force", effective_date="2025-10-01",
                    summary="Preferential industrial goods access with Switzerland, Norway, Iceland & Liechtenstein.",
                    official_reference="India–EFTA TEPA (effective 1 Oct 2025)",
                ),
                TradeAgreement(
                    id="IN_EU_FTA", name="India–EU FTA", exporter_iso2="IN",
                    partner_iso2_list=["DE", "FR", "IT", "NL", "ES", "BE", "PL", "SE"],
                    status="signed_pending_ratification", effective_date="2026-12-16 (Signed)",
                    summary="Signed Dec 16, 2026 in Brussels; awaiting parliamentary ratification before tariff elimination applies.",
                    official_reference="India–EU FTA (signed 16 Dec 2026)",
                ),
                TradeAgreement(
                    id="IN_UAE_CEPA", name="India–UAE CEPA", exporter_iso2="IN",
                    partner_iso2_list=["AE"], status="in_force", effective_date="2022-05-01",
                    summary="Zero or reduced duties across engineering, leather, and pharmaceuticals; verify UAE re-export consumption.",
                    official_reference="India–UAE CEPA (effective 1 May 2022)",
                ),
                TradeAgreement(
                    id="IN_AUS_ECTA", name="India–Australia ECTA", exporter_iso2="IN",
                    partner_iso2_list=["AU"], status="in_force", effective_date="2022-12-29",
                    summary="0% duty access for qualifying Indian textiles, footwear, machinery, and pharmaceuticals.",
                    official_reference="India–Australia ECTA (effective 29 Dec 2022)",
                ),
                TradeAgreement(
                    id="IN_OMN_CEPA", name="India–Oman CEPA", exporter_iso2="IN",
                    partner_iso2_list=["OM"], status="signed_pending_ratification", effective_date="2025-12-18 (Signed)",
                    summary="Signed Dec 18, 2025; GCC tariff concessions awaiting operational notification.",
                    official_reference="India–Oman CEPA (signed 18 Dec 2025)",
                ),
                TradeAgreement(
                    id="IN_JPN_CEPA", name="India–Japan CEPA", exporter_iso2="IN",
                    partner_iso2_list=["JP"], status="in_force", effective_date="2011-08-01",
                    summary="Preferential tariff elimination subject to product-specific rules of origin.",
                    official_reference="India–Japan CEPA",
                ),
                TradeAgreement(
                    id="IN_ASEAN_AITIGA", name="ASEAN–India AITIGA", exporter_iso2="IN",
                    partner_iso2_list=["VN", "SG", "MY", "ID", "TH", "PH"], status="in_force", effective_date="2010-01-01",
                    summary="ASEAN–India Trade in Goods Agreement preferential duties with Form AI Certificate of Origin.",
                    official_reference="ASEAN–India TIG Agreement",
                ),
            ]
            db.add_all(agreements)
            db.commit()

        if db.query(TariffRate).count() == 0:
            tariff_rows = [
                ("IN", "GB", "850152", "IN_UK_CETA", 2.7, 0.0, "eligible_with_coo", "CTSH or >=40% Regional Value Content", ["UKCA/CE Marking", "DGFT Electronic CoO"], ["UK Ecodesign IE3/IE4"], "No TRQ"),
                ("IN", "DE", "850152", "IN_EU_FTA", 2.7, 0.0, "pending_fta_ratification", "Signed 16 Dec 2026; MFN applies until ratification", ["CE Declaration", "EUR.1 / REX (post-ratification)"], ["EU Ecodesign (EU) 2019/1781"], "No TRQ"),
                ("IN", "FR", "850152", "IN_EU_FTA", 2.7, 0.0, "pending_fta_ratification", "Signed 16 Dec 2026; MFN applies until ratification", ["CE Declaration"], ["EU Ecodesign (EU) 2019/1781"], "No TRQ"),
                ("IN", "NL", "850152", "IN_EU_FTA", 2.7, 0.0, "pending_fta_ratification", "Signed 16 Dec 2026; MFN applies until ratification", ["CE Declaration"], ["EU Ecodesign (EU) 2019/1781"], "No TRQ"),
                ("IN", "AE", "850152", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "CTH + 40% Value Addition in India", ["India-UAE CEPA CoO"], ["MoIAT Low-Voltage Conformity"], "No TRQ"),
                ("IN", "AU", "850152", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "CTSH + 35% Qualifying Value Content", ["ECTA CoO"], ["AS/NZS MEPS Efficiency"], "No TRQ"),
                ("IN", "CH", "850152", "IN_EFTA_TEPA", 1.8, 0.0, "eligible_with_coo", "CTH or 40% non-originating threshold", ["EFTA TEPA Origin Declaration"], ["Swiss EstI Safety"], "No TRQ"),
                ("IN", "OM", "850152", "IN_OMN_CEPA", 5.0, 0.0, "pending_fta_ratification", "Signed Dec 2025; awaiting operational notice", ["GCC / Oman CoO"], ["DGSM Conformity"], "No TRQ"),
                ("IN", "JP", "850152", "IN_JPN_CEPA", 0.0, 0.0, "eligible_with_coo", "MFN 0% on most multi-phase AC motors", ["Commercial Invoice"], ["JIS Safety"], "No TRQ"),
                ("IN", "US", "850152", None, 2.5, None, "mfn_only", "Standard US HTS MFN rate", ["Commercial Invoice", "ISF 10+2"], ["DOE 10 CFR 431", "UL/CSA"], "No TRQ"),
                ("IN", "BR", "850152", None, 16.2, None, "mfn_only", "Mercosur CET applies unless Ex-Tarifario", ["SISCOMEX Licence"], ["INMETRO Efficiency Label"], "Ex-Tarifario check"),
                ("IN", "VN", "850152", "IN_ASEAN_AITIGA", 5.0, 2.0, "eligible_with_coo", "AITIGA 35% RVC + CTSH", ["Form AI CoO"], ["TCVN / CR Mark"], "No TRQ"),
                ("IN", "SG", "850152", "IN_ASEAN_AITIGA", 0.0, 0.0, "eligible_with_coo", "Singapore MFN 0%", ["Commercial Invoice"], ["EnterpriseSG Safety"], "No TRQ"),
                ("IN", "GB", "850440", "IN_UK_CETA", 2.0, 0.0, "eligible_with_coo", "CTSH or 40% RVC", ["UK-India CoO", "UKCA"], ["UK RoHS / EMC"], "No TRQ"),
                ("IN", "DE", "850440", "IN_EU_FTA", 2.3, 0.0, "pending_fta_ratification", "MFN 2.3% until EU FTA ratification", ["CE EMC & LVD"], ["EU RoHS, REACH, WEEE"], "No TRQ"),
                ("IN", "US", "850440", None, 1.5, None, "mfn_only", "Standard US MFN rate", ["FCC Part 15", "UL 1741"], ["FCC & UL Listing"], "No TRQ"),
                ("IN", "AE", "850440", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "CTH + 40% VA", ["UAE CEPA CoO"], ["ECAS Certification"], "No TRQ"),
                ("IN", "AU", "850440", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "35% QVC", ["ECTA CoO"], ["RCM Mark"], "No TRQ"),
                ("IN", "US", "300490", None, 0.0, None, "mfn_only", "0% MFN on finished pharma", ["FDA ANDA/NDC", "GMP"], ["DSCSA Serialization"], "No TRQ"),
                ("IN", "DE", "300490", "IN_EU_FTA", 0.0, 0.0, "pending_fta_ratification", "0% MFN", ["EU GMP", "QP Release"], ["EU FMD"], "No TRQ"),
                ("IN", "GB", "300490", "IN_UK_CETA", 0.0, 0.0, "eligible_with_coo", "0% duty", ["MHRA Authorization"], ["UK GMP/GDP"], "No TRQ"),
                ("IN", "GB", "640399", "IN_UK_CETA", 8.0, 0.0, "eligible_with_coo", "Change of Chapter + Indian leather assembly", ["UK-India CoO"], ["UK REACH Cr-VI"], "No TRQ"),
                ("IN", "DE", "640399", "IN_EU_FTA", 8.0, 0.0, "pending_fta_ratification", "MFN 8.0% until EU FTA ratification", ["EU Footwear Labelling"], ["EU REACH + EUDR"], "No TRQ"),
                ("IN", "US", "640399", None, 8.5, None, "mfn_only", "US HTS MFN 8.5%", ["FTC Marking"], ["CPSIA"], "No TRQ"),
                ("IN", "DE", "720851", "IN_EU_FTA", 0.0, 0.0, "pending_fta_ratification", "MFN 0% subject to EU Steel TRQ & CBAM", ["Mill Test Cert", "CBAM MRV"], ["EU CBAM Surrender (2026+)"], "EU Steel TRQ (25% out-of-quota)"),
                ("IN", "GB", "720851", "IN_UK_CETA", 0.0, 0.0, "eligible_with_coo", "0% duty subject to UK Steel TRQ", ["Mill Test Cert"], ["UK Steel Safeguard TRQ"], "UK Steel TRQ"),
                ("IN", "US", "843290", None, 0.0, None, "mfn_only", "0% MFN", ["Commercial Invoice"], ["EPA / OSHA"], "No TRQ"),
                ("IN", "DE", "843290", "IN_EU_FTA", 1.7, 0.0, "pending_fta_ratification", "MFN 1.7% until ratification", ["CE Machinery"], ["EU Machinery Regulation"], "No TRQ"),
            ]
            for exp, imp, hs, ag_id, mfn, pref, elig, roo, certs, ntms, quota in tariff_rows:
                db.add(
                    TariffRate(
                        exporter_iso2=exp, importer_iso2=imp, hs_code=hs, agreement_id=ag_id,
                        mfn_duty_pct=mfn, preferential_duty_pct=pref, eligibility_status=elig,
                        effective_from=now_iso,
                        rule_of_origin=roo, required_certificates=certs, ntm_requirements=ntms,
                        quota_note=quota, version=1, is_active=True, data_status="official",
                        source="WTO_INDIA_FTA_SCHEDULES", source_id="WTO_INDIA_FTA_SCHEDULES", retrieved_at=now_iso,
                    )
                )
            db.commit()

        if db.query(FreightLane).count() == 0:
            base_rates = {
                "AE": (0.22, "7-12 days"), "OM": (0.24, "6-10 days"), "SG": (0.26, "8-14 days"),
                "VN": (0.28, "10-16 days"), "JP": (0.34, "16-22 days"), "KR": (0.35, "15-21 days"),
                "AU": (0.38, "18-24 days"), "DE": (0.42, "22-30 days"), "NL": (0.42, "21-29 days"),
                "FR": (0.43, "22-30 days"), "IT": (0.43, "19-26 days"), "GB": (0.44, "22-30 days"),
                "CH": (0.48, "24-32 days"), "US": (0.52, "26-34 days"), "CA": (0.54, "26-35 days"),
                "MX": (0.55, "28-36 days"), "BR": (0.58, "28-38 days"),
            }
            for dest_iso, (r_kg, transit) in base_rates.items():
                for mode, mult, min_c, m_transit in [
                    ("SEA_FCL", 1.0, 350.0, transit),
                    ("SEA_LCL", 1.25, 220.0, transit),
                    ("AIR", 4.8, 450.0, "3-6 days"),
                ]:
                    db.add(
                        FreightLane(
                            id=f"lane_IN_{dest_iso}_{mode}",
                            origin_iso2="IN",
                            destination_iso2=dest_iso,
                            mode=mode,
                            rate_per_kg_usd=round(r_kg * mult, 3),
                            min_charge_usd=min_c,
                            transit_days=m_transit,
                            source_id="TRADEBRIDGE_FREIGHT_BENCHMARK",
                            updated_at=now_iso,
                        )
                    )
            db.commit()

        # 6. Country Regulatory / Risk / News Notes
        if db.query(CountryNote).count() == 0:
            notes = [
                CountryNote(id="cn_gb_1", country_iso2="GB", kind="news", severity="info", title="India–UK CETA Operational", summary="Preferential 0% UK tariff access active since July 15, 2026 with Electronic CoO.", source="GOV.UK / DGFT", published_at="2026-07-15"),
                CountryNote(id="cn_de_1", country_iso2="DE", kind="regulation", severity="warning", title="EU CBAM Definitive Phase", summary="Importers of iron, steel (HS 72xx) and aluminium (HS 76xx) must surrender CBAM certificates or pay punitive defaults.", source="European Commission", published_at="2026-01-01"),
                CountryNote(id="cn_de_2", country_iso2="DE", kind="news", severity="info", title="India–EU FTA Signed", summary="Signed December 16, 2026 in Brussels; awaiting formal European Parliament and Council ratification.", source="EC / PIB India", published_at="2026-12-16"),
                CountryNote(id="cn_us_1", country_iso2="US", kind="risk", severity="info", title="Open Sea Manifest Transparency", summary="US CBP maritime bills of lading are public under FOIA; verify UL/DOE efficiency compliance for electrical imports.", source="US CBP / DOE", published_at="2026-10-10"),
                CountryNote(id="cn_ae_1", country_iso2="AE", kind="risk", severity="warning", title="Re-Export Hub Screening", summary="UAE acts as a GCC/Africa re-export hub; distinguish domestic consumption from transit shipments.", source="India–UAE CEPA Joint Review", published_at="2026-09-01"),
                CountryNote(id="cn_in_1", country_iso2="IN", kind="regulation", severity="warning", title="Customs Act Section 135AA & DPDP Rules", summary="Publishing non-public Indian customs party shipment logs is prohibited; B2B contact data requires explicit DPDP consent.", source="CBIC / MeitY India", published_at="2026-11-01"),
            ]
            db.add_all(notes)
            db.commit()

        # 7. Platform Roles, Companies, Cross-Category Marketplace Listings, RFQs & Orders
        if db.query(PlatformRole).count() == 0:
            db.add_all([
                PlatformRole(id="exporter", label="Exporter", perspective_code="exporter", description="FOB/CIF export pricing & opportunity discovery"),
                PlatformRole(id="manufacturer", label="Manufacturer", perspective_code="manufacturer", description="Factory cost, capacity & rules-of-origin view"),
                PlatformRole(id="freight_forwarder", label="Freight forwarder", perspective_code="freight_forwarder", description="Lane logistics, container & clearance costs"),
                PlatformRole(id="importer", label="Importer", perspective_code="importer", description="CIF/DDP landed cost, duty & supplier discovery"),
                PlatformRole(id="distributor", label="Distributor", perspective_code="distributor", description="Wholesale margin & regional distribution"),
                PlatformRole(id="retailer", label="Retailer", perspective_code="retailer", description="Final landed shelf pricing"),
                PlatformRole(id="end_customer", label="End customer", perspective_code="end_customer", description="Total tax-inclusive landed cost"),
            ])
            db.commit()

        if seed_demo:
            # Fictional tenants come from app/data/demo/demo_dataset.json (schema-validated, flagged DEMO_FICTIONAL).
            demo_password = os.environ.get("TRADEBRIDGE_DEMO_PASSWORD") or secrets.token_urlsafe(12)
            added = seed_demo_dataset(db, demo_password)
            if added.get("users") and not os.environ.get("TRADEBRIDGE_DEMO_PASSWORD"):
                print(f"Demo users created. Generated password for all demo accounts: {demo_password}")
            print(f"Demo data added: {added or 'nothing (tables already populated)'}")


        from scripts.fill_missing_coordinates import fill

        print(f"Filled capital coordinates for {fill(db)} territories the World Bank list lacks")
        print("Ingestion complete!")
    finally:
        db.close()


if __name__ == "__main__":
    run_ingestion(seed_demo="--demo" in sys.argv)
    sys.exit(0)
