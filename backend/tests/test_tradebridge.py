from fastapi.testclient import TestClient

from app.main import app


def test_health_and_seeded_data():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["seeded_countries"] >= 11
        assert data["seeded_hs_codes"] >= 6
        assert data["seeded_observations"] >= 30


def test_opportunity_engine_three_scores_and_signals():
    with TestClient(app) as client:
        resp = client.post(
            "/v1/opportunities/search",
            json={"origin_country": "IN", "hs_code": "850152", "quantity": 1000},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["hs_code"] == "850152"
        assert len(body["results"]) >= 5

        top = body["results"][0]
        assert "market_attractiveness" in top["scores"]
        assert "trade_feasibility" in top["scores"]
        assert "commercial_profitability_score" in top["scores"]

        all_codes = {s["code"] for r in body["results"] for s in r["signals"]}
        assert "RE_EXPORT_HUB_CAUTION" in all_codes
        assert "FTA_PENDING_UPSIDE" in all_codes
        assert "COMPETITOR_WEAKNESS" in all_codes
        assert "DOMESTIC_PRODUCTION_GAP" in all_codes
        assert "SEASONAL_DEMAND" in all_codes


def test_product_intelligence_trends_and_competitors():
    with TestClient(app) as client:
        resp = client.get("/v1/products/850152/intelligence")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["yearly_trends"]) >= 3
        assert len(data["top_competitor_exporters"]) >= 4


def test_landed_cost_incoterms_vat_cbam_and_currency():
    with TestClient(app) as client:
        fob = client.post(
            "/v1/landed-cost/calculate",
            json={
                "origin_country": "IN",
                "destination_country": "GB",
                "hs_code": "850152",
                "quantity": 500,
                "unit_factory_cost_usd": 130.0,
                "unit_weight_kg": 20.0,
                "incoterm": "FOB",
                "apply_preferential_fta": True,
                "display_currency": "INR",
            },
        ).json()

        cif = client.post(
            "/v1/landed-cost/calculate",
            json={
                "origin_country": "IN",
                "destination_country": "GB",
                "hs_code": "850152",
                "quantity": 500,
                "unit_factory_cost_usd": 130.0,
                "unit_weight_kg": 20.0,
                "incoterm": "CIF",
                "apply_preferential_fta": True,
                "display_currency": "INR",
            },
        ).json()

        assert fob["total_landed_cost_usd"] == cif["total_landed_cost_usd"]
        assert cif["quoted_price_total_usd"] > fob["quoted_price_total_usd"]
        assert cif["applicable_duty_pct"] == 0.0
        assert cif["display_currency"] == "INR"
        assert cif["fx_rate_usd_to_display"] > 50.0

        cbam_default = client.post(
            "/v1/landed-cost/calculate",
            json={
                "origin_country": "IN",
                "destination_country": "DE",
                "hs_code": "720851",
                "quantity": 100,
                "unit_factory_cost_usd": 615.0,
                "unit_weight_kg": 1000.0,
                "incoterm": "CIF",
            },
        ).json()
        cbam_verified = client.post(
            "/v1/landed-cost/calculate",
            json={
                "origin_country": "IN",
                "destination_country": "DE",
                "hs_code": "720851",
                "quantity": 100,
                "unit_factory_cost_usd": 615.0,
                "unit_weight_kg": 1000.0,
                "incoterm": "CIF",
                "verified_emissions_tco2_per_ton": 1.42,
            },
        ).json()
        assert cbam_default["cbam_total_usd"] > cbam_verified["cbam_total_usd"] > 0


def test_matching_quotes_orders_risk_and_freight():
    with TestClient(app) as client:
        matches = client.get("/v1/rfqs/rfq_gb_motors_01/matches")
        assert matches.status_code == 200
        assert matches.json()[0]["passed_hard_filters"] is True

        quotes = client.get("/v1/rfqs/rfq_gb_motors_01/quotes")
        assert quotes.status_code == 200
        assert "confidential_floor_price_usd" not in quotes.json()[0]

        neg = client.post(
            "/v1/negotiation/analyze",
            json={
                "hs_code": "850152",
                "destination_iso2": "GB",
                "seller_quoted_unit_price_usd": 172.0,
                "buyer_target_unit_price_usd": 152.0,
                "confidential_seller_floor_usd": 158.0,
            },
        )
        assert neg.status_code == 200
        assert neg.json()["suggested_counteroffer_usd"] >= 158.0
        assert "158" not in neg.json()["guidance"]

        fq = client.post(
            "/v1/freight/quotes",
            json={"origin_country": "IN", "destination_country": "GB", "total_weight_kg": 5000, "mode": "SEA_FCL"},
        )
        assert fq.status_code == 200
        assert fq.json()["estimated_freight_usd"] > 0

        risk = client.post(
            "/v1/risk/assess",
            json={"company_id": "comp_gb_midlands_eng", "destination_country": "GB", "payment_method": "LC"},
        )
        assert risk.status_code == 200
        assert risk.json()["risk_band"] == "low"

        orders = client.get("/v1/orders")
        assert orders.status_code == 200
        assert len(orders.json()) >= 1


def test_ai_advisor_grounded_answer():
    with TestClient(app) as client:
        resp = client.post(
            "/v1/advisor/ask",
            json={"question": "Where should I export industrial motors from India?", "origin_country": "IN"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["cited_records"]) >= 1
        assert "850152" in data["answer"]
