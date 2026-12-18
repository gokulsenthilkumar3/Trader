from sqlalchemy.orm import Session

from app.db.models import (
    Company,
    Country,
    HSCode,
    Product,
    Quotation,
    RFQ,
    TariffRate,
    TradeAgreement,
    TradeObservation,
    TradeOrder,
)


def seed_database(db: Session) -> None:
    """Populate initial countries, HS codes, multi-year trends, 2026 FTAs, companies, RFQs, and orders."""
    if db.query(Country).count() > 0:
        return

    countries = [
        Country(
            iso2="IN", iso3="IND", name="India", region="South Asia",
            currency="INR", fx_to_usd=0.0118, standard_vat_pct=18.0,
            is_reexport_hub=False, customs_disclosure_policy="restricted_s135aa",
            ease_of_entry_score=74.0,
        ),
        Country(
            iso2="CN", iso3="CHN", name="China", region="East Asia",
            currency="CNY", fx_to_usd=0.138, standard_vat_pct=13.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=72.0,
        ),
        Country(
            iso2="DE", iso3="DEU", name="Germany", region="European Union",
            currency="EUR", fx_to_usd=1.08, standard_vat_pct=19.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=86.0,
        ),
        Country(
            iso2="GB", iso3="GBR", name="United Kingdom", region="Europe",
            currency="GBP", fx_to_usd=1.27, standard_vat_pct=20.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=89.0,
        ),
        Country(
            iso2="AE", iso3="ARE", name="United Arab Emirates", region="Middle East",
            currency="AED", fx_to_usd=0.2723, standard_vat_pct=5.0,
            is_reexport_hub=True, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=91.0,
        ),
        Country(
            iso2="AU", iso3="AUS", name="Australia", region="Oceania",
            currency="AUD", fx_to_usd=0.65, standard_vat_pct=10.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=88.0,
        ),
        Country(
            iso2="JP", iso3="JPN", name="Japan", region="East Asia",
            currency="JPY", fx_to_usd=0.0066, standard_vat_pct=10.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=84.0,
        ),
        Country(
            iso2="US", iso3="USA", name="United States", region="North America",
            currency="USD", fx_to_usd=1.0, standard_vat_pct=0.0,
            is_reexport_hub=False, customs_disclosure_policy="open_manifest",
            ease_of_entry_score=85.0,
        ),
        Country(
            iso2="BR", iso3="BRA", name="Brazil", region="Latin America",
            currency="BRL", fx_to_usd=0.18, standard_vat_pct=17.0,
            is_reexport_hub=False, customs_disclosure_policy="open_manifest",
            ease_of_entry_score=64.0,
        ),
        Country(
            iso2="VN", iso3="VNM", name="Vietnam", region="ASEAN",
            currency="VND", fx_to_usd=0.000039, standard_vat_pct=10.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=76.0,
        ),
        Country(
            iso2="OM", iso3="OMN", name="Oman", region="Middle East",
            currency="OMR", fx_to_usd=2.60, standard_vat_pct=5.0,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=82.0,
        ),
        Country(
            iso2="CH", iso3="CHE", name="Switzerland", region="EFTA",
            currency="CHF", fx_to_usd=1.13, standard_vat_pct=8.1,
            is_reexport_hub=False, customs_disclosure_policy="aggregated_only",
            ease_of_entry_score=90.0,
        ),
    ]
    db.add_all(countries)

    hs_codes = [
        HSCode(
            code="850152", revision="HS2022", chapter="85",
            title="AC electric motors, multi-phase, output >750W to 75kW",
            sector="Industrial Machinery & Electrical", default_unit="NUMBER",
            cbam_covered=False, cbam_default_intensity_tco2_per_ton=0.0,
            india_export_strength_score=84.0,
            india_production_gap_note="Strong domestic foundry and copper winding clusters in Coimbatore, Pune, Rajkot.",
        ),
        HSCode(
            code="850440", revision="HS2022", chapter="85",
            title="Static converters (inverters, UPS, industrial power supplies)",
            sector="Power Electronics", default_unit="NUMBER",
            cbam_covered=False, cbam_default_intensity_tco2_per_ton=0.0,
            india_export_strength_score=81.0,
            india_production_gap_note="Rapid EMS scale-up under India PLI electronics ecosystem.",
        ),
        HSCode(
            code="300490", revision="HS2022", chapter="30",
            title="Medicaments in measured doses (generic pharmaceuticals)",
            sector="Pharmaceuticals", default_unit="KG",
            cbam_covered=False, cbam_default_intensity_tco2_per_ton=0.0,
            india_export_strength_score=94.0,
            india_production_gap_note="Global generics leader (Hyderabad, Ahmedabad, Baddi); requires GMP/EMA/FDA approvals.",
        ),
        HSCode(
            code="640399", revision="HS2022", chapter="64",
            title="Footwear with outer soles of rubber/plastics and uppers of leather",
            sector="Leather & Footwear", default_unit="PAIR",
            cbam_covered=False, cbam_default_intensity_tco2_per_ton=0.0,
            india_export_strength_score=86.0,
            india_production_gap_note="Clusters in Agra, Kanpur, Chennai/Ambur; tariff advantage under UK CETA & UAE CEPA.",
        ),
        HSCode(
            code="720851", revision="HS2022", chapter="72",
            title="Flat-rolled products of iron or non-alloy steel, hot-rolled, >10mm",
            sector="Metals & Steel (CBAM-Exposed)", default_unit="TONNE",
            cbam_covered=True, cbam_default_intensity_tco2_per_ton=2.35,
            india_export_strength_score=78.0,
            india_production_gap_note="Exposed to EU CBAM definitive phase (2026+); verified MRV carbon data lowers certificate cost.",
        ),
        HSCode(
            code="843290", revision="HS2022", chapter="84",
            title="Parts of agricultural, horticultural or forestry machinery",
            sector="Agricultural Machinery", default_unit="KG",
            cbam_covered=False, cbam_default_intensity_tco2_per_ton=0.0,
            india_export_strength_score=85.0,
            india_production_gap_note="Strong cost-competitiveness from Ludhiana/Rajkot precision engineering hubs.",
        ),
    ]
    db.add_all(hs_codes)

    agreements = [
        TradeAgreement(
            id="IN_UK_CETA", name="India–UK CETA", exporter_iso2="IN",
            partner_iso2_list=["GB"], status="in_force", effective_date="2026-07-15",
            summary="Duty-free or concessional market access across ~99% of Indian tariff lines entering the UK.",
            official_reference="UK–India CETA (effective 15 Jul 2026)",
        ),
        TradeAgreement(
            id="IN_EFTA_TEPA", name="India–EFTA TEPA", exporter_iso2="IN",
            partner_iso2_list=["CH"], status="in_force", effective_date="2025-10-01",
            summary="Preferential industrial goods access with Switzerland, Norway, Iceland & Liechtenstein.",
            official_reference="India–EFTA TEPA (effective 1 Oct 2025)",
        ),
        TradeAgreement(
            id="IN_EU_FTA", name="India–EU FTA", exporter_iso2="IN",
            partner_iso2_list=["DE"], status="signed_pending_ratification", effective_date="2026-12-16 (Signed)",
            summary="Signed Dec 16, 2026 in Brussels; awaiting European Parliament/Council & Indian Cabinet ratification before tariff cuts apply.",
            official_reference="India–EU FTA (signed 16 Dec 2026)",
        ),
        TradeAgreement(
            id="IN_UAE_CEPA", name="India–UAE CEPA", exporter_iso2="IN",
            partner_iso2_list=["AE"], status="in_force", effective_date="2022-05-01",
            summary="Zero or reduced duties across most engineering, leather, and pharmaceutical lines; note UAE re-export dynamics.",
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
            summary="Signed Dec 18, 2025; broad GCC tariff concessions pending final operational notification.",
            official_reference="India–Oman CEPA (signed 18 Dec 2025)",
        ),
        TradeAgreement(
            id="IN_JPN_CEPA", name="India–Japan CEPA", exporter_iso2="IN",
            partner_iso2_list=["JP"], status="in_force", effective_date="2011-08-01",
            summary="Phased preferential tariff reductions subject to strict product-specific rules of origin.",
            official_reference="India–Japan CEPA",
        ),
    ]
    db.add_all(agreements)

    observations_data = [
        ("DE", "WLD", "IMPORT", "850152", "2025", 1420_000_000, 118_000_000, 6_450_000, "NUMBER", 11.4, 0.21, 58.0, "Q2-Q4"),
        ("GB", "WLD", "IMPORT", "850152", "2025", 495_000_000, 41_200_000, 2_100_000, "NUMBER", 9.8, 0.29, 76.0, "Q1-Q3"),
        ("US", "WLD", "IMPORT", "850152", "2025", 2_680_000_000, 215_000_000, 11_400_000, "NUMBER", 13.2, 0.34, 62.0, "Q2-Q4"),
        ("AE", "WLD", "IMPORT", "850152", "2025", 310_000_000, 28_500_000, 1_550_000, "NUMBER", 7.6, 0.24, 89.0, "Q4-Q1"),
        ("AU", "WLD", "IMPORT", "850152", "2025", 385_000_000, 31_000_000, 1_620_000, "NUMBER", 14.8, 0.38, 84.0, "Q3-Q4"),
        ("BR", "WLD", "IMPORT", "850152", "2025", 265_000_000, 23_000_000, 1_240_000, "NUMBER", 16.5, 0.41, 67.0, "Q2-Q3"),
        ("VN", "WLD", "IMPORT", "850152", "2025", 410_000_000, 39_500_000, 2_480_000, "NUMBER", 19.2, 0.46, 73.0, "Q1-Q4"),
        ("JP", "WLD", "IMPORT", "850152", "2025", 520_000_000, 38_000_000, 2_050_000, "NUMBER", 5.4, 0.44, 48.0, "Q2-Q4"),
        ("OM", "WLD", "IMPORT", "850152", "2025", 92_000_000, 8_400_000, 440_000, "NUMBER", 12.1, 0.33, 91.0, "Q4-Q1"),
        ("CH", "WLD", "IMPORT", "850152", "2025", 295_000_000, 20_500_000, 1_020_000, "NUMBER", 8.5, 0.30, 69.0, "Q2-Q4"),
        ("DE", "WLD", "IMPORT", "850152", "2023", 1150_000_000, 101_000_000, 5_650_000, "NUMBER", 6.2, 0.22, 55.0, "Q2-Q4"),
        ("DE", "WLD", "IMPORT", "850152", "2024", 1275_000_000, 109_000_000, 6_020_000, "NUMBER", 10.8, 0.21, 57.0, "Q2-Q4"),
        ("GB", "WLD", "IMPORT", "850152", "2023", 412_000_000, 36_000_000, 1_900_000, "NUMBER", 5.1, 0.30, 74.0, "Q1-Q3"),
        ("GB", "WLD", "IMPORT", "850152", "2024", 451_000_000, 38_400_000, 1_980_000, "NUMBER", 9.5, 0.29, 75.0, "Q1-Q3"),
        ("US", "WLD", "IMPORT", "850152", "2023", 2_140_000_000, 180_000_000, 9_800_000, "NUMBER", 7.8, 0.35, 60.0, "Q2-Q4"),
        ("US", "WLD", "IMPORT", "850152", "2024", 2_367_000_000, 196_000_000, 10_450_000, "NUMBER", 10.6, 0.34, 61.0, "Q2-Q4"),
        ("CN", "WLD", "EXPORT", "850152", "2025", 3_420_000_000, 310_000_000, 19_200_000, "NUMBER", 4.2, 0.25, 0.0, "Q1-Q4"),
        ("DE", "WLD", "EXPORT", "850152", "2025", 2_180_000_000, 145_000_000, 7_800_000, "NUMBER", 3.1, 0.22, 0.0, "Q2-Q4"),
        ("IN", "WLD", "EXPORT", "850152", "2025", 645_000_000, 56_000_000, 4_120_000, "NUMBER", 17.8, 0.18, 0.0, "Q2-Q4"),
        ("VN", "WLD", "EXPORT", "850152", "2025", 490_000_000, 44_000_000, 2_850_000, "NUMBER", 14.5, 0.29, 0.0, "Q1-Q4"),
        ("JP", "WLD", "EXPORT", "850152", "2025", 910_000_000, 55_000_000, 3_100_000, "NUMBER", 2.4, 0.24, 0.0, "Q2-Q4"),
        ("DE", "WLD", "IMPORT", "850440", "2025", 4_120_000_000, 185_000_000, 18_500_000, "NUMBER", 12.8, 0.26, 61.0, "Q2-Q4"),
        ("GB", "WLD", "IMPORT", "850440", "2025", 1_650_000_000, 74_000_000, 7_200_000, "NUMBER", 10.2, 0.28, 79.0, "Q3-Q4"),
        ("US", "WLD", "IMPORT", "850440", "2025", 9_400_000_000, 420_000_000, 41_000_000, "NUMBER", 15.1, 0.36, 68.0, "Q2-Q4"),
        ("AU", "WLD", "IMPORT", "850440", "2025", 980_000_000, 44_000_000, 4_150_000, "NUMBER", 17.4, 0.42, 88.0, "Q3-Q1"),
        ("AE", "WLD", "IMPORT", "850440", "2025", 720_000_000, 35_000_000, 3_600_000, "NUMBER", 9.1, 0.25, 92.0, "Q4-Q1"),
        ("CN", "WLD", "EXPORT", "850440", "2025", 11_200_000_000, 520_000_000, 53_000_000, "NUMBER", 8.4, 0.28, 0.0, "Q1-Q4"),
        ("IN", "WLD", "EXPORT", "850440", "2025", 1_450_000_000, 62_000_000, 7_100_000, "NUMBER", 22.6, 0.19, 0.0, "Q2-Q4"),
        ("DE", "WLD", "EXPORT", "850440", "2025", 3_800_000_000, 140_000_000, 14_500_000, "NUMBER", 5.2, 0.21, 0.0, "Q2-Q4"),
        ("US", "WLD", "IMPORT", "300490", "2025", 48_500_000_000, 320_000_000, 320_000_000, "KG", 9.6, 0.19, 54.0, "Q1-Q4"),
        ("DE", "WLD", "IMPORT", "300490", "2025", 22_400_000_000, 175_000_000, 175_000_000, "KG", 8.2, 0.22, 49.0, "Q1-Q4"),
        ("GB", "WLD", "IMPORT", "300490", "2025", 11_800_000_000, 96_000_000, 96_000_000, "KG", 10.5, 0.25, 67.0, "Q1-Q4"),
        ("BR", "WLD", "IMPORT", "300490", "2025", 4_350_000_000, 52_000_000, 52_000_000, "KG", 14.3, 0.28, 71.0, "Q2-Q4"),
        ("AU", "WLD", "IMPORT", "300490", "2025", 5_100_000_000, 44_000_000, 44_000_000, "KG", 11.2, 0.27, 81.0, "Q1-Q4"),
        ("IN", "WLD", "EXPORT", "300490", "2025", 18_900_000_000, 215_000_000, 215_000_000, "KG", 12.1, 0.17, 0.0, "Q1-Q4"),
        ("DE", "WLD", "EXPORT", "300490", "2025", 26_100_000_000, 195_000_000, 195_000_000, "KG", 6.4, 0.20, 0.0, "Q1-Q4"),
        ("GB", "WLD", "IMPORT", "640399", "2025", 1_920_000_000, 58_000_000, 68_000_000, "PAIR", 7.4, 0.27, 89.0, "Q3-Q4"),
        ("DE", "WLD", "IMPORT", "640399", "2025", 3_150_000_000, 92_000_000, 108_000_000, "PAIR", 6.1, 0.24, 83.0, "Q3-Q4"),
        ("US", "WLD", "IMPORT", "640399", "2025", 6_800_000_000, 210_000_000, 245_000_000, "PAIR", 5.8, 0.39, 92.0, "Q3-Q4"),
        ("AE", "WLD", "IMPORT", "640399", "2025", 640_000_000, 22_000_000, 26_500_000, "PAIR", 11.8, 0.26, 94.0, "Q4-Q1"),
        ("AU", "WLD", "IMPORT", "640399", "2025", 710_000_000, 21_500_000, 25_000_000, "PAIR", 8.9, 0.35, 91.0, "Q2-Q3"),
        ("CN", "WLD", "EXPORT", "640399", "2025", 4_800_000_000, 180_000_000, 215_000_000, "PAIR", -2.3, 0.31, 0.0, "Q3-Q4"),
        ("VN", "WLD", "EXPORT", "640399", "2025", 3_950_000_000, 140_000_000, 162_000_000, "PAIR", 8.5, 0.28, 0.0, "Q3-Q4"),
        ("IN", "WLD", "EXPORT", "640399", "2025", 2_180_000_000, 82_000_000, 106_000_000, "PAIR", 13.7, 0.21, 0.0, "Q3-Q4"),
        ("DE", "WLD", "IMPORT", "720851", "2025", 1_850_000_000, 2_180_000_000, 2_180_000, "TONNE", 4.5, 0.23, 52.0, "Q2-Q3"),
        ("GB", "WLD", "IMPORT", "720851", "2025", 620_000_000, 725_000_000, 725_000, "TONNE", 6.3, 0.29, 74.0, "Q2-Q3"),
        ("AE", "WLD", "IMPORT", "720851", "2025", 910_000_000, 1_160_000_000, 1_160_000, "TONNE", 12.6, 0.31, 86.0, "Q4-Q1"),
        ("VN", "WLD", "IMPORT", "720851", "2025", 1_450_000_000, 1_950_000_000, 1_950_000, "TONNE", 15.2, 0.44, 68.0, "Q1-Q4"),
        ("CN", "WLD", "EXPORT", "720851", "2025", 3_100_000_000, 4_200_000_000, 4_200_000, "TONNE", 5.1, 0.29, 0.0, "Q1-Q4"),
        ("IN", "WLD", "EXPORT", "720851", "2025", 1_120_000_000, 1_510_000_000, 1_510_000, "TONNE", 9.8, 0.22, 0.0, "Q2-Q3"),
        ("US", "WLD", "IMPORT", "843290", "2025", 1_640_000_000, 195_000_000, 195_000_000, "KG", 8.7, 0.26, 51.0, "Q1-Q2"),
        ("DE", "WLD", "IMPORT", "843290", "2025", 940_000_000, 112_000_000, 112_000_000, "KG", 7.1, 0.21, 47.0, "Q1-Q2"),
        ("BR", "WLD", "IMPORT", "843290", "2025", 420_000_000, 54_000_000, 54_000_000, "KG", 14.9, 0.33, 63.0, "Q3-Q4"),
        ("AU", "WLD", "IMPORT", "843290", "2025", 380_000_000, 41_000_000, 41_000_000, "KG", 11.6, 0.30, 82.0, "Q2-Q3"),
        ("IN", "WLD", "EXPORT", "843290", "2025", 510_000_000, 74_000_000, 74_000_000, "KG", 16.4, 0.19, 0.0, "Q1-Q3"),
        ("CN", "WLD", "EXPORT", "843290", "2025", 1_240_000_000, 175_000_000, 175_000_000, "KG", 6.2, 0.24, 0.0, "Q1-Q4"),
    ]

    for row in observations_data:
        rep, part, flow, hs, per, val, kg, qty, unit, yoy, hhi, dep, peak = row
        db.add(
            TradeObservation(
                reporter_iso2=rep, partner_iso2=part, flow=flow, hs_code=hs,
                period=per, trade_value_usd=val, net_weight_kg=kg, quantity=qty,
                quantity_unit=unit, yoy_growth_pct=yoy, supplier_concentration_hhi=hhi,
                import_dependency_pct=dep, seasonal_peak_quarter=peak,
                version=1, is_active=True, data_status="SEEDED_ILLUSTRATIVE",
                source="SEED_UN_COMTRADE_BENCHMARK", source_updated_at="2026-11-15",
            )
        )

    tariff_rows = [
        ("IN", "GB", "850152", "IN_UK_CETA", 2.7, 0.0, "eligible_with_coo", "CTSH or >=40% Regional Value Content", ["UKCA/CE Marking", "Electronic Certificate of Origin (DGFT)"], ["UK Ecodesign motor efficiency (IE3/IE4)"], "No TRQ"),
        ("IN", "DE", "850152", "IN_EU_FTA", 2.7, 0.0, "pending_fta_ratification", "Signed 16 Dec 2026; verify ratification date before applying 0%", ["CE Declaration of Conformity", "EUR.1 / REX Statement (post-ratification)"], ["EU Ecodesign Reg (EU) 2019/1781 IE3/IE4"], "No TRQ"),
        ("IN", "AE", "850152", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "CTH + 40% Value Addition in India", ["India-UAE CEPA CoO"], ["ESMA / MoIAT conformity if low-voltage"], "No TRQ"),
        ("IN", "AU", "850152", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "CTSH + 35% Qualifying Value Content", ["ECTA Certificate of Origin"], ["AS/NZS MEPS motor efficiency compliance"], "No TRQ"),
        ("IN", "CH", "850152", "IN_EFTA_TEPA", 1.8, 0.0, "eligible_with_coo", "CTH or 40% non-originating threshold", ["EFTA TEPA Origin Declaration"], ["Swiss EstI electrical safety compliance"], "No TRQ"),
        ("IN", "OM", "850152", "IN_OMN_CEPA", 5.0, 0.0, "pending_fta_ratification", "Signed 18 Dec 2025; awaiting operational notification", ["GCC / Oman CoO"], ["DGSM conformity"], "No TRQ"),
        ("IN", "JP", "850152", "IN_JPN_CEPA", 0.0, 0.0, "eligible_with_coo", "MFN is already 0% on most industrial AC motors", ["Commercial Invoice & Packing List"], ["JIS / PSE where applicable"], "No TRQ"),
        ("IN", "US", "850152", None, 2.5, None, "mfn_only", "No India-US FTA; standard MFN rate applies", ["Commercial Invoice", "ISF 10+2 Filing"], ["DOE Energy Conservation Standards (10 CFR 431)", "UL / CSA"], "No TRQ"),
        ("IN", "BR", "850152", None, 16.2, None, "mfn_only", "Mercosur CET applies; check Ex-Tarifario exceptions", ["SISCOMEX Import Licence"], ["INMETRO mandatory efficiency label"], "Ex-Tarifario available if no local equivalent"),
        ("IN", "VN", "850152", None, 5.0, 2.0, "verify_origin_rule", "ASEAN-India AITIGA preferential review ongoing", ["Form AI Certificate of Origin"], ["CR Mark / TCVN safety check"], "No TRQ"),
        ("IN", "GB", "850440", "IN_UK_CETA", 2.0, 0.0, "eligible_with_coo", "CTSH or 40% RVC", ["UK-India CoO", "UKCA"], ["RoHS / EMC Directive"], "No TRQ"),
        ("IN", "DE", "850440", "IN_EU_FTA", 2.3, 0.0, "pending_fta_ratification", "Signed Dec 2026; MFN 2.3% until entry into force", ["CE EMC & LVD Test Reports"], ["EU RoHS, REACH, WEEE"], "No TRQ"),
        ("IN", "AU", "850440", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "35% QVC", ["ECTA CoO"], ["RCM Regulatory Compliance Mark"], "No TRQ"),
        ("IN", "US", "850440", None, 1.5, None, "mfn_only", "Standard MFN rate", ["FCC Part 15", "UL 1741 / 62109"], ["FCC & UL safety listing"], "No TRQ"),
        ("IN", "AE", "850440", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "CTH + 40% VA", ["UAE CEPA CoO"], ["ECAS certification"], "No TRQ"),
        ("IN", "GB", "640399", "IN_UK_CETA", 8.0, 0.0, "eligible_with_coo", "Change of Chapter + Indian leather/assembly rules", ["UK-India CoO"], ["REACH restricted substances (Cr-VI)"], "No TRQ"),
        ("IN", "DE", "640399", "IN_EU_FTA", 8.0, 0.0, "pending_fta_ratification", "MFN 8.0% until India-EU FTA ratification", ["EU Footwear Labelling"], ["EU REACH + EUDR leather traceability"], "No TRQ"),
        ("IN", "US", "640399", None, 8.5, None, "mfn_only", "Standard MFN rate (varies 8.5%-10%)", ["FTC Footwear Marking"], ["CPSIA if youth sizes"], "No TRQ"),
        ("IN", "AE", "640399", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "40% VA", ["UAE CEPA CoO"], ["GCC labelling in Arabic/English"], "No TRQ"),
        ("IN", "AU", "640399", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "CTH + 35% QVC", ["ECTA CoO"], ["Australian care/country of origin label"], "No TRQ"),
        ("IN", "DE", "720851", "IN_EU_FTA", 0.0, 0.0, "pending_fta_ratification", "MFN 0%, but subject to EU Steel Safeguard TRQ & CBAM", ["Mill Test Certificate", "CBAM Verified Emissions Report"], ["EU CBAM Certificate Surrender (2026+)", "EU Steel Safeguard Quota Check"], "EU Steel Safeguard TRQ (25% out-of-quota)"),
        ("IN", "GB", "720851", "IN_UK_CETA", 0.0, 0.0, "eligible_with_coo", "0% MFN/CETA; UK Safeguard TRQ applies", ["Mill Test Certificate"], ["UK Steel Safeguard TRQ"], "UK Steel TRQ applies"),
        ("IN", "AE", "720851", "IN_UAE_CEPA", 5.0, 0.0, "eligible_with_coo", "Melt & Pour origin criteria", ["UAE CEPA CoO", "Mill Test Certificate"], ["ESMA steel quality mark"], "No TRQ"),
        ("IN", "VN", "720851", None, 5.0, 2.5, "verify_origin_rule", "AITIGA tariff check + Vietnam AD/safeguard check", ["Form AI CoO"], ["Vietnam steel import quality inspection"], "Check Vietnam safeguard duties"),
        ("IN", "US", "300490", None, 0.0, None, "mfn_only", "0% MFN duty on finished pharma", ["US FDA ANDA / NDC", "GMP Certificate"], ["DSCSA serialization", "US FDA facility inspection"], "No TRQ"),
        ("IN", "DE", "300490", "IN_EU_FTA", 0.0, 0.0, "pending_fta_ratification", "0% MFN duty", ["EU GMP", "QP Batch Release"], ["EU Falsified Medicines Directive"], "No TRQ"),
        ("IN", "GB", "300490", "IN_UK_CETA", 0.0, 0.0, "eligible_with_coo", "0% duty", ["MHRA Marketing Authorization"], ["UK GMP / GDP"], "No TRQ"),
        ("IN", "BR", "300490", None, 8.0, None, "mfn_only", "Mercosur CET varies 0-14%", ["ANVISA Registration"], ["ANVISA GMP inspection"], "No TRQ"),
        ("IN", "AU", "300490", "IN_AUS_ECTA", 0.0, 0.0, "eligible_with_coo", "0% duty", ["TGA ARTG Listing"], ["TGA GMP clearance"], "No TRQ"),
        ("IN", "US", "843290", None, 0.0, None, "mfn_only", "0% MFN for qualifying agri machinery parts", ["Commercial Invoice"], ["EPA/OSHA where motorized"], "No TRQ"),
        ("IN", "DE", "843290", "IN_EU_FTA", 1.7, 0.0, "pending_fta_ratification", "MFN 1.7% until ratification", ["CE Machinery Directive"], ["EU Machinery Regulation"], "No TRQ"),
        ("IN", "BR", "843290", None, 14.0, None, "mfn_only", "High Mercosur tariff unless Ex-Tarifario", ["SISCOMEX"], ["NR-12 Safety Standard"], "Ex-Tarifario check"),
        ("IN", "AU", "843290", "IN_AUS_ECTA", 5.0, 0.0, "eligible_with_coo", "35% QVC", ["ECTA CoO"], ["Biosecurity cleanliness inspection (DAFF)"], "No TRQ"),
    ]

    for row in tariff_rows:
        exp, imp, hs, ag_id, mfn, pref, elig, roo, certs, ntms, quota = row
        db.add(
            TariffRate(
                exporter_iso2=exp, importer_iso2=imp, hs_code=hs, agreement_id=ag_id,
                mfn_duty_pct=mfn, preferential_duty_pct=pref, eligibility_status=elig,
                rule_of_origin=roo, required_certificates=certs, ntm_requirements=ntms,
                quota_note=quota, version=1, is_active=True, data_status="SEEDED_ILLUSTRATIVE",
                source="SEED_WTO_WITS_BENCHMARK", retrieved_at="2026-12-18",
            )
        )

    companies = [
        Company(
            id="comp_in_kovai_motors", tenant_id="comp_in_kovai_motors",
            name="Kovai Precision Drives Pvt Ltd", country_iso2="IN",
            role="exporter", business_type="Manufacturer", hs_codes=["850152", "850440"],
            certifications=["ISO 9001", "CE", "IE3 Efficiency", "UL"],
            verification_status="verified_kyb",
            registry_refs={"iec": "3209018472", "gstin_verified": True, "mca_active": True},
            annual_capacity_units=120000, estimated_annual_demand_usd=0.0,
            purchasing_contact="exports@kovaidrives.example", sanctions_status="clear",
            moq_units=50, lead_time_days=22, risk_score=11.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_EXPORTER_ONBOARDING",
            last_updated="2026-12-10",
        ),
        Company(
            id="comp_in_bharat_power", tenant_id="comp_in_bharat_power",
            name="BharatVolt Power Systems Ltd", country_iso2="IN",
            role="exporter", business_type="Manufacturer", hs_codes=["850440", "850152"],
            certifications=["ISO 9001", "CE", "UL", "RoHS"],
            verification_status="verified_kyb",
            registry_refs={"iec": "0314092811", "gstin_verified": True, "mca_active": True},
            annual_capacity_units=85000, estimated_annual_demand_usd=0.0,
            purchasing_contact="global-sales@bharatvolt.example", sanctions_status="clear",
            moq_units=100, lead_time_days=28, risk_score=14.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_EXPORTER_ONBOARDING",
            last_updated="2026-12-08",
        ),
        Company(
            id="comp_in_agra_tannery", tenant_id="comp_in_agra_tannery",
            name="Yamuna Heritage Footwear Exports", country_iso2="IN",
            role="exporter", business_type="Manufacturer", hs_codes=["640399"],
            certifications=["ISO 9001", "LWG Gold", "REACH Compliant"],
            verification_status="verified_kyb",
            registry_refs={"iec": "0618004921", "gstin_verified": True, "mca_active": True},
            annual_capacity_units=450000, estimated_annual_demand_usd=0.0,
            purchasing_contact="trade@yamunafootwear.example", sanctions_status="clear",
            moq_units=500, lead_time_days=30, risk_score=16.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_EXPORTER_ONBOARDING",
            last_updated="2026-12-05",
        ),
        Company(
            id="comp_in_deccan_steel", tenant_id="comp_in_deccan_steel",
            name="Deccan Low-Carbon Alloys Ltd", country_iso2="IN",
            role="exporter", business_type="Manufacturer", hs_codes=["720851"],
            certifications=["ISO 9001", "CBAM MRV Verified", "EN 10025"],
            verification_status="verified_kyb",
            registry_refs={"iec": "0912044519", "gstin_verified": True, "mca_active": True},
            annual_capacity_units=250000, estimated_annual_demand_usd=0.0,
            purchasing_contact="cbam-desk@deccanalloys.example", sanctions_status="clear",
            moq_units=200, lead_time_days=25, risk_score=13.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_EXPORTER_ONBOARDING",
            last_updated="2026-12-12",
        ),
        Company(
            id="comp_de_rhein_ind", tenant_id="comp_de_rhein_ind",
            name="RheinWerk Industrieantriebe GmbH", country_iso2="DE",
            role="importer", business_type="OEM & Distributor", hs_codes=["850152", "850440"],
            certifications=["ISO 9001", "CE"],
            verification_status="verified_kyb",
            registry_refs={"eori": "DE48291044", "vat_verified": True},
            annual_capacity_units=60000, estimated_annual_demand_usd=4_200_000.0,
            purchasing_contact="procurement@rheinwerk.example", sanctions_status="clear",
            moq_units=100, lead_time_days=30, risk_score=9.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_BUYER_RFQ",
            last_updated="2026-12-11",
        ),
        Company(
            id="comp_gb_midlands_eng", tenant_id="comp_gb_midlands_eng",
            name="Midlands Motion & Gear Ltd", country_iso2="GB",
            role="importer", business_type="Wholesaler & Distributor", hs_codes=["850152", "640399"],
            certifications=["UKCA", "ISO 9001"],
            verification_status="verified_kyb",
            registry_refs={"companies_house": "08914231", "eori": "GB992817220000"},
            annual_capacity_units=40000, estimated_annual_demand_usd=2_850_000.0,
            purchasing_contact="sourcing@midlandsmotion.example", sanctions_status="clear",
            moq_units=100, lead_time_days=25, risk_score=10.0,
            dpdp_consent_verified=True, data_provenance="OPTED_IN_BUYER_RFQ",
            last_updated="2026-12-14",
        ),
        Company(
            id="comp_us_heartland_mfg", tenant_id="comp_us_heartland_mfg",
            name="Heartland Industrial Supply Inc.", country_iso2="US",
            role="importer", business_type="Distributor", hs_codes=["850152", "843290"],
            certifications=["UL", "ISO 9001"],
            verification_status="verified_kyb",
            registry_refs={"source": "US_CBP_PUBLIC_MANIFEST_OPTED_IN"},
            annual_capacity_units=95000, estimated_annual_demand_usd=6_500_000.0,
            purchasing_contact="imports@heartlandsupply.example", sanctions_status="clear",
            moq_units=250, lead_time_days=35, risk_score=12.0,
            dpdp_consent_verified=True, data_provenance="US_FOIA_MANIFEST_AND_OPT_IN",
            last_updated="2026-12-09",
        ),
    ]
    db.add_all(companies)

    products = [
        Product(
            id="prod_kovai_ie3_7kw", company_id="comp_in_kovai_motors",
            name="7.5 kW IE3 3-Phase Cast-Iron Induction Motor", hs_code="850152",
            origin_iso2="IN", unit_price_usd=138.0, unit_weight_kg=42.0,
            quantity_unit="NUMBER", moq_units=50,
            specifications={"power_kw": 7.5, "efficiency": "IE3", "voltage": "400V 50Hz"},
            certifications=["ISO 9001", "CE", "IE3 Efficiency"],
        ),
        Product(
            id="prod_bharat_inv_15kw", company_id="comp_in_bharat_power",
            name="15 kW Industrial VFD / Static Converter", hs_code="850440",
            origin_iso2="IN", unit_price_usd=210.0, unit_weight_kg=14.0,
            quantity_unit="NUMBER", moq_units=100,
            specifications={"power_kw": 15.0, "ip_rating": "IP54"},
            certifications=["ISO 9001", "CE", "UL", "RoHS"],
        ),
        Product(
            id="prod_yamuna_boot", company_id="comp_in_agra_tannery",
            name="Goodyear-Welted Leather Safety/Work Footwear", hs_code="640399",
            origin_iso2="IN", unit_price_usd=18.5, unit_weight_kg=1.1,
            quantity_unit="PAIR", moq_units=500,
            specifications={"upper": "Full-grain buffalo leather", "sole": "Nitrile rubber"},
            certifications=["ISO 9001", "LWG Gold", "REACH Compliant"],
        ),
        Product(
            id="prod_deccan_hrc", company_id="comp_in_deccan_steel",
            name="DRI-EAF Low-Carbon Hot Rolled Steel Plate (>10mm)", hs_code="720851",
            origin_iso2="IN", unit_price_usd=615.0, unit_weight_kg=1000.0,
            quantity_unit="TONNE", moq_units=200,
            specifications={"grade": "S355J2", "verified_tco2_per_ton": 1.42},
            certifications=["ISO 9001", "CBAM MRV Verified", "EN 10025"],
        ),
    ]
    db.add_all(products)

    rfqs = [
        RFQ(
            id="rfq_gb_motors_01", tenant_id="comp_gb_midlands_eng",
            buyer_company_id="comp_gb_midlands_eng",
            hs_code="850152", title="1,200 units IE3 Multi-Phase AC Motors (5.5–11 kW)",
            destination_iso2="GB", quantity=1200, target_unit_price_usd=162.0,
            incoterm="CIF", required_certifications=["CE", "ISO 9001"],
            delivery_window_days=40, status="open",
        ),
        RFQ(
            id="rfq_de_drives_02", tenant_id="comp_de_rhein_ind",
            buyer_company_id="comp_de_rhein_ind",
            hs_code="850152", title="2,000 units Industrial AC Motors 400V IE3",
            destination_iso2="DE", quantity=2000, target_unit_price_usd=155.0,
            incoterm="CIF", required_certifications=["CE", "IE3 Efficiency"],
            delivery_window_days=45, status="open",
        ),
        RFQ(
            id="rfq_us_agri_03", tenant_id="comp_us_heartland_mfg",
            buyer_company_id="comp_us_heartland_mfg",
            hs_code="850152", title="800 units NEMA/UL Industrial Motors",
            destination_iso2="US", quantity=800, target_unit_price_usd=170.0,
            incoterm="FOB", required_certifications=["UL", "ISO 9001"],
            delivery_window_days=35, status="open",
        ),
    ]
    db.add_all(rfqs)

    quotations = [
        Quotation(
            id="quote_kovai_01", tenant_id="comp_in_kovai_motors",
            rfq_id="rfq_gb_motors_01",
            supplier_company_id="comp_in_kovai_motors",
            quoted_unit_price_usd=172.0, confidential_floor_price_usd=151.0,
            incoterm="CIF", lead_time_days=22,
            notes="Includes UK-India CETA Electronic CoO for 0% UK import duty.",
        )
    ]
    db.add_all(quotations)

    orders = [
        TradeOrder(
            id="po_tb_2026_001",
            tenant_id="comp_gb_midlands_eng",
            rfq_id="rfq_gb_motors_01",
            buyer_company_id="comp_gb_midlands_eng",
            supplier_company_id="comp_in_kovai_motors",
            hs_code="850152",
            destination_iso2="GB",
            quantity=500,
            agreed_unit_price_usd=166.0,
            incoterm="CIF",
            total_contract_value_usd=83000.0,
            payment_terms="30% Advance / 70% Irrevocable L/C at Sight",
            documents_checklist={
                "commercial_invoice": "ready",
                "packing_list": "ready",
                "electronic_coo_uk_ceta": "submitted_dgft",
                "marine_insurance_policy": "pending",
                "bill_of_lading": "pending_shipment",
            },
            status="coo_in_progress",
        )
    ]
    db.add_all(orders)
    db.commit()
