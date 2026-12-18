from fastapi.testclient import TestClient

from app.main import app


def test_health_and_seeded_data():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["seeded_countries"] >= 10
        assert data["seeded_hs_codes"] >= 6
        assert data["seeded_observations"] >= 20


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

        # UAE must carry re-export hub caution signal
        ae = next(r for r in body["results"] if r["country_iso2"] == "AE")
        assert any(s["code"] == "RE_EXPORT_HUB_CAUTION" for s in ae["signals"])

        # Germany must flag India-EU FTA signed but pending ratification
        de = next(r for r in body["results"] if r["country_iso2"] == "DE")
        assert any(s["code"] == "FTA_PENDING_UPSIDE" for s in de["signals"])


def test_landed_cost_incoterms_vat_and_cbam():
    with TestClient(app) as client:
        # Compare CIF vs FOB vs DDP (no double counting; DDP includes duty & clearance)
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
            },
        ).json()

        # Economic landed cost is consistent regardless of seller quote Incoterm
        assert fob["total_landed_cost_usd"] == cif["total_landed_cost_usd"]
        assert cif["quoted_price_total_usd"] > fob["quoted_price_total_usd"]
        # UK CETA effective July 2026 -> 0% duty
        assert cif["applicable_duty_pct"] == 0.0
        assert cif["recoverable_vat_total_usd"] > 0

        # CBAM default vs verified emissions for Steel HS 720851 into Germany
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


def test_matching_and_negotiation_confidentiality():
    with TestClient(app) as client:
        matches = client.get("/v1/rfqs/rfq_gb_motors_01/matches")
        assert matches.status_code == 200
        rows = matches.json()
        assert len(rows) >= 1
        assert rows[0]["passed_hard_filters"] is True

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
        data = neg.json()
        assert data["suggested_counteroffer_usd"] >= 158.0
        # Ensure confidential floor figure is not exposed verbatim in guidance text
        assert "158" not in data["guidance"]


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
