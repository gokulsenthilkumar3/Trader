from fastapi.testclient import TestClient

from app.main import app


def test_health_and_seeded_data():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        data = resp.json()
        assert data["status"] == "ok"
        assert data["version"] == "0.2.0"
        assert data["seeded_countries"] >= 11
        assert data["seeded_hs_codes"] >= 6
        assert data["seeded_observations"] >= 30


def test_opportunity_engine_provenance_and_all_signals():
    with TestClient(app) as client:
        resp = client.post(
            "/v1/opportunities/search",
            json={"origin_country": "IN", "hs_code": "850152", "quantity": 1000},
        )
        assert resp.status_code == 200
        body = resp.json()
        top = body["results"][0]
        assert top["data_status"] == "SEEDED_ILLUSTRATIVE"
        assert top["classification_version"] == "HS2022"
        assert top["source_updated_at"] != ""

        all_codes = {s["code"] for r in body["results"] for s in r["signals"]}
        assert "RE_EXPORT_HUB_CAUTION" in all_codes
        assert "FTA_PENDING_UPSIDE" in all_codes
        assert "COMPETITOR_WEAKNESS" in all_codes
        assert "DOMESTIC_PRODUCTION_GAP" in all_codes
        assert "SEASONAL_DEMAND" in all_codes


def test_landed_cost_all_incoterms_vat_cbam_and_provenance():
    with TestClient(app) as client:
        incoterms = ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
        quotes = []
        landed_totals = []
        for term in incoterms:
            res = client.post(
                "/v1/landed-cost/calculate",
                json={
                    "origin_country": "IN",
                    "destination_country": "GB",
                    "hs_code": "850152",
                    "quantity": 500,
                    "unit_factory_cost_usd": 130.0,
                    "unit_weight_kg": 20.0,
                    "incoterm": term,
                    "apply_preferential_fta": True,
                    "display_currency": "INR",
                },
            )
            assert res.status_code == 200
            d = res.json()
            quotes.append(d["quoted_price_total_usd"])
            landed_totals.append(d["total_landed_cost_usd"])
            assert d["tariff_data_status"] == "SEEDED_ILLUSTRATIVE"

        # Economic landed cost is invariant across seller quote Incoterms (no double counting)
        assert len(set(landed_totals)) == 1
        # Seller quote responsibility strictly increases across EXW -> DDP
        assert quotes == sorted(quotes)
        assert quotes[0] < quotes[-1]


def test_tenant_isolation_bola_and_audit_logs():
    with TestClient(app) as client:
        # 1. Buyer B (DE) cannot read Buyer A (GB)'s RFQ quotes -> 403 Forbidden
        forbidden_quotes = client.get(
            "/v1/rfqs/rfq_gb_motors_01/quotes",
            headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
        )
        assert forbidden_quotes.status_code == 403

        # 2. Buyer A (GB) CAN read their own RFQ quotes, and confidential floor is never exposed
        own_quotes = client.get(
            "/v1/rfqs/rfq_gb_motors_01/quotes",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
        )
        assert own_quotes.status_code == 200
        assert len(own_quotes.json()) >= 1
        assert "confidential_floor_price_usd" not in own_quotes.json()[0]

        # 3. Buyer B cannot create an RFQ impersonating Buyer A -> 403 Forbidden
        spoof_rfq = client.post(
            "/v1/rfqs",
            headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
            json={
                "buyer_company_id": "comp_gb_midlands_eng",
                "hs_code": "850152",
                "title": "Unauthorized spoofed RFQ",
                "destination_iso2": "GB",
                "quantity": 100,
                "target_unit_price_usd": 150.0,
            },
        )
        assert spoof_rfq.status_code == 403

        # 4. Authorized supplier creates a quote -> audit log records SUBMIT_QUOTATION
        submit_ok = client.post(
            "/v1/quotes",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter", "X-User-Id": "u_kovai"},
            json={
                "rfq_id": "rfq_gb_motors_01",
                "supplier_company_id": "comp_in_kovai_motors",
                "quoted_unit_price_usd": 168.0,
                "confidential_floor_price_usd": 149.0,
                "incoterm": "CIF",
                "lead_time_days": 20,
                "notes": "Test quote",
            },
        )
        assert submit_ok.status_code == 200

        logs = client.get(
            "/v1/audit-logs",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
        )
        assert logs.status_code == 200
        assert any(l["action"] == "SUBMIT_QUOTATION" for l in logs.json())


def test_matching_negotiation_risk_and_advisor():
    with TestClient(app) as client:
        matches = client.get("/v1/rfqs/rfq_gb_motors_01/matches")
        assert matches.status_code == 200
        assert matches.json()[0]["passed_hard_filters"] is True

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

        adv = client.post(
            "/v1/advisor/ask",
            json={"question": "Where should I export industrial motors from India?", "origin_country": "IN"},
        )
        assert adv.status_code == 200
        assert "850152" in adv.json()["answer"]
