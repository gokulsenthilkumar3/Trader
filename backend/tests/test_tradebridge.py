from datetime import datetime, timezone
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_health_and_reference_endpoints(test_db_engine):
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["countries_count"] >= 5
        assert h.json()["hs_codes_count"] >= 2

        prods = client.get("/products?search=motor&page=1&pageSize=10")
        assert prods.status_code == 200
        p_data = prods.json()
        assert p_data["total"] >= 1
        assert "chapters" in p_data

        cnts = client.get("/countries")
        assert cnts.status_code == 200
        assert cnts.json()["total"] >= 5
        assert "regions" in cnts.json()

        roles = client.get("/roles")
        assert roles.status_code == 200
        assert len(roles.json()) >= 2

        orgs = client.get("/organizations")
        assert orgs.status_code == 200
        assert len(orgs.json()) >= 3

        fx = client.get("/fx/rates")
        assert fx.status_code == 200
        rates = fx.json()["rates"]
        assert rates["INR"] > 10.0
        for banned in ("FOK", "KID", "TVD", "GGP", "IMP", "JEP", "SLL", "CNH", "CLF", "XDR"):
            assert banned not in rates


def test_country_and_region_profiles(test_db_engine):
    with TestClient(app) as client:
        cp = client.get("/countries/GB")
        assert cp.status_code == 200
        assert cp.json()["country"]["iso2"] == "GB"
        assert len(cp.json()["top_products"]) >= 1

        rp = client.get("/regions/europe-and-central-asia")
        assert rp.status_code == 200
        assert rp.json()["country_count"] >= 2


def test_opportunities_paginated_and_reports(test_db_engine):
    with TestClient(app) as client:
        opp = client.post(
            "/opportunities/search",
            json={"origin_country": "IN", "hs_code": "850152", "quantity": 1000, "page": 1, "pageSize": 2},
        )
        assert opp.status_code == 200
        body = opp.json()
        assert len(body["items"]) == 2
        assert body["total"] >= 4
        assert body["totalPages"] >= 2
        assert len(body["items"][0]["sparkline"]) >= 1

        rep = client.get("/reports/overview?hs=850152&origin=IN&currency=INR")
        assert rep.status_code == 200
        r_data = rep.json()
        assert r_data["currency"] == "INR"
        assert len(r_data["demand_trend_line"]) >= 1
        assert len(r_data["top_destination_bar"]) >= 1
        assert len(r_data["landed_cost_stacked_bar"]) >= 1
        assert len(r_data["order_status_funnel"]) >= 1


def test_marketplace_facets_and_listings(test_db_engine):
    with TestClient(app) as client:
        facets = client.get("/marketplace/facets")
        assert facets.status_code == 200
        assert facets.json()["total"] == 3

        dig = client.get("/marketplace/listings?category=digital_exports")
        assert dig.status_code == 200
        assert dig.json()["total"] == 1
        assert dig.json()["items"][0]["subcategory"] == "saas"


def test_landed_cost_all_incoterms_and_cbam(test_db_engine):
    with TestClient(app) as client:
        incoterms = ["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"]
        quotes = []
        landed = []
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
                    "display_currency": "INR",
                },
            )
            assert res.status_code == 200
            d = res.json()
            quotes.append(d["quoted_price_total_usd"])
            landed.append(d["total_landed_cost_usd"])
        assert len(set(landed)) == 1
        assert quotes == sorted(quotes)


def test_tenant_isolation_bola_and_audit_logs(test_db_engine):
    with TestClient(app) as client:
        forbidden = client.get(
            "/v1/rfqs/rfq_gb_motors_01/quotes",
            headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
        )
        assert forbidden.status_code == 403

        own = client.get(
            "/v1/rfqs/rfq_gb_motors_01/quotes",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
        )
        assert own.status_code == 200
        assert "confidential_floor_price_usd" not in own.json()[0]

        dup = client.post(
            "/v1/quotes",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter", "X-User-Id": "u1"},
            json={"rfq_id": "rfq_gb_motors_01", "supplier_company_id": "comp_in_kovai_motors", "quoted_unit_price_usd": 168.0},
        )
        assert dup.status_code == 409  # seed already holds an active quote from this supplier

        new_rfq = client.post(
            "/v1/rfqs",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={"buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "Fresh motors RFQ",
                  "destination_iso2": "GB", "quantity": 500, "target_unit_price_usd": 150.0},
        )
        assert new_rfq.status_code == 200, new_rfq.text
        submit_ok = client.post(
            "/v1/quotes",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter", "X-User-Id": "u1"},
            json={
                "rfq_id": new_rfq.json()["id"],
                "supplier_company_id": "comp_in_kovai_motors",
                "quoted_unit_price_usd": 168.0,
                "confidential_floor_price_usd": 149.0,
                "incoterm": "CIF",
                "lead_time_days": 20,
                "notes": "Verified test quote",
            },
        )
        assert submit_ok.status_code == 200

        logs = client.get(
            "/v1/audit-logs",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
        )
        assert logs.status_code == 200
        assert any(l["action"] == "SUBMIT_QUOTATION" for l in logs.json())


def test_weighted_scoring_volume_verdict_and_perspectives(test_db_engine):
    with TestClient(app) as client:
        vol_opp = client.post(
            "/opportunities/search",
            json={
                "origin_country": "IN",
                "hs_code": "850152",
                "volume_focus": True,
                "sort_by": "import_quantity",
                "sort_dir": "desc",
                "page": 1,
                "pageSize": 5,
            },
        )
        assert vol_opp.status_code == 200
        items = vol_opp.json()["items"]
        assert items[0]["import_quantity"] >= items[-1]["import_quantity"]
        assert "factor_scores" in items[0]["scores"]
        assert items[0]["verdict"]["verdict"] in ("Strong", "Watch", "Avoid")

        v_res = client.get("/opportunities/verdict?hs_code=850152&origin=IN&destination=GB&perspective=exporter")
        assert v_res.status_code == 200
        assert v_res.json()["verdict"]["best_incoterm"] in ("EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP")

        brief = client.get("/perspectives/exporter/brief?hs_code=850152&origin=IN&destination=US")
        assert brief.status_code == 200
        b_json = brief.json()
        assert len(b_json["schemes_and_incentives"]) >= 1
        assert len(b_json["tailored_kpis"]) == 4


def test_extended_reports_preferences_exports_and_integrations(test_db_engine):
    with TestClient(app) as client:
        rep = client.get("/reports/markets?hs=850152&origin=IN&currency=USD")
        assert rep.status_code == 200
        r = rep.json()
        for key in (
            "product_country_heatmap",
            "yoy_region_heatmap",
            "tariff_country_heatmap",
            "margin_heatmap",
            "seasonality_heatmap",
            "treemap_chapters",
            "sankey_routes",
            "radar_scoring",
        ):
            assert key in r

        saved = client.post(
            "/reports/saved",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={"name": "Test Matrix", "description": "Grid", "config_json": {"subTab": "overview"}, "is_shared": True},
        )
        assert saved.status_code == 200
        tok = saved.json()["share_token"]
        shared = client.get(f"/reports/shared/{tok}")
        assert shared.status_code == 200
        assert shared.json()["name"] == "Test Matrix"

        pref_put = client.put(
            "/preferences",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={"theme": "dark", "accent": "indigo", "density": "compact", "default_hs_code": "850152", "default_currency": "INR"},
        )
        assert pref_put.status_code == 200
        assert pref_put.json()["theme"] == "dark"

        sheet = client.post(
            "/integrations",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={"kind": "google_sheets", "name": "Live Sheet", "config_json": {}},
        )
        assert sheet.status_code == 200
        ftok = sheet.json()["config_json"]["feed_token"]
        feed = client.get(f"/integrations/feeds/sheets/{ftok}.csv?hs_code=850152&origin=IN")
        assert feed.status_code == 200
        assert "iso2,country" in feed.text

        for fmt in ("csv", "xlsx", "pdf", "ics"):
            exp = client.post(
                "/export",
                json={"format": fmt, "title": "Export Test", "rows": [{"iso2": "GB", "val": 100}]},
            )
            assert exp.status_code == 200
            assert len(exp.content) > 20


def test_landed_cost_vat_exclusion_insurance_scenarios_and_provenance(test_db_engine):
    with TestClient(app) as client:
        # 1. Single-product lookup + data sources registry
        prod = client.get("/products/by-code/850152")
        assert prod.status_code == 200
        assert "motor" in prod.json()["title"].lower()

        srcs = client.get("/v1/data-sources")
        assert srcs.status_code == 200
        assert any(s["id"] == "WTO_INDIA_FTA_SCHEDULES" for s in srcs.json())

        # 2. Recoverable VAT must NEVER inflate total_landed_cost_usd even when toggled on
        no_vat_req = {
            "origin_country": "IN",
            "destination_country": "GB",
            "hs_code": "850152",
            "quantity": 1000,
            "unit_factory_cost_usd": 42.0,
            "unit_weight_kg": 8.5,
            "incoterm": "CIF",
            "include_recoverable_vat": False,
            "insurance_base": "110_CIF",
            "insurance_pct_of_cif": 0.5,
        }
        with_vat_req = {**no_vat_req, "include_recoverable_vat": True}
        r1 = client.post("/v1/landed-cost", json=no_vat_req)
        r2 = client.post("/v1/landed-cost", json=with_vat_req)
        assert r1.status_code == 200 and r2.status_code == 200
        d1, d2 = r1.json(), r2.json()
        assert d1["total_landed_cost_usd"] == d2["total_landed_cost_usd"]
        assert d2["recoverable_vat"]["cash_flow_only"] is True
        assert d2["recoverable_vat_total_usd"] > 0
        assert any(li["scope"] == "cash_flow_recoverable" for li in d2["line_items"])
        assert not any(li["scope"] == "cash_flow_recoverable" for li in d1["line_items"])
        assert d2["benchmark_price_source"] == "UN_COMTRADE_UNIT_VALUE"
        assert "LIVE_INGESTED_OFFICIAL" not in d2["tariff_source_label"]
        assert len(d2["required_documents"]) >= 3

        # 3. ICC 110% of CIF insurance must exceed CFR insurance base
        cfr_ins_res = client.post("/v1/landed-cost", json={**no_vat_req, "insurance_base": "CFR"}).json()
        ins_110 = next(x["total_usd"] for x in d1["line_items"] if "Insurance" in x["component"])
        ins_cfr = next(x["total_usd"] for x in cfr_ins_res["line_items"] if "Insurance" in x["component"])
        assert ins_110 > ins_cfr

        # 4. Explicit USER_INPUT selling price override reflects exact seller summary
        user_priced = client.post(
            "/v1/landed-cost",
            json={**no_vat_req, "target_buyer_selling_price_usd": 80.0},
        ).json()
        assert user_priced["benchmark_price_source"] == "USER_INPUT"
        assert user_priced["seller_summary"]["est_profit_usd"] is not None

        # 5. Scenario comparison returns all 4 Incoterms & multi-destination rankings
        sc = client.post("/v1/landed-cost/scenarios", json=no_vat_req)
        assert sc.status_code == 200
        sc_json = sc.json()
        assert [s["incoterm"] for s in sc_json["incoterm_scenarios"]] == ["EXW", "FOB", "CIF", "DDP"]
        assert len(sc_json["destination_ranking"]) >= 3


def test_order_status_and_document_updates_enforce_org_isolation(test_db_engine):
    with TestClient(app) as client:
        # Unrelated company cannot update order status
        bad_status = client.patch(
            "/v1/orders/po_1/status",
            headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
            json={"status": "shipped"},
        )
        assert bad_status.status_code == 403

        # Supplier party can advance status & update document checklist
        ok_status = client.patch(
            "/v1/orders/po_1/status",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={"status": "shipped"},
        )
        assert ok_status.status_code == 200
        assert ok_status.json()["status"] == "shipped"

        ok_doc = client.post(
            "/v1/orders/po_1/documents",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={"document_name": "bill_of_lading", "status": "issued"},
        )
        assert ok_doc.status_code == 200
        assert ok_doc.json()["documents_checklist"]["bill_of_lading"] == "issued"


def test_jwt_strict_auth_mode_cors_and_tariff_date_windows(test_db_engine):
    from app.core.config import settings
    from app.services.landed_cost import _is_schedule_active_on

    # 1. Tariff effective_from / effective_to date window guards
    assert _is_schedule_active_on("2025-01-01", "", "2026-12-18") is True
    assert _is_schedule_active_on("2025-01-01", "2025-12-31", "2026-12-18") is False
    assert _is_schedule_active_on("2028-01-01", "", "2026-12-18") is False

    with TestClient(app) as client:
        # 2. Mint signed dev JWT under demo_headers mode
        tok_res = client.post(
            "/v1/auth/token?user_id=alice&org_id=comp_gb_midlands_eng&role=importer"
        )
        assert tok_res.status_code == 200
        jwt_token = tok_res.json()["access_token"]

        me_jwt = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {jwt_token}"})
        assert me_jwt.status_code == 200
        assert me_jwt.json()["auth_method"] == "jwt_bearer"
        assert me_jwt.json()["org_id"] == "comp_gb_midlands_eng"

        # 3. Under jwt_strict mode, unauthenticated / header-only / tampered requests fail 401
        prev_mode = settings.auth_mode
        settings.auth_mode = "jwt_strict"
        try:
            spoof_headers = client.get(
                "/v1/auth/me",
                headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "admin"},
            )
            assert spoof_headers.status_code == 401

            bad_sig = client.get(
                "/v1/auth/me",
                headers={"Authorization": f"Bearer {jwt_token}tampered"},
            )
            assert bad_sig.status_code == 401

            disabled_dev_tok = client.post("/v1/auth/token")
            assert disabled_dev_tok.status_code == 403

            valid_strict = client.get(
                "/v1/auth/me",
                headers={"Authorization": f"Bearer {jwt_token}"},
            )
            assert valid_strict.status_code == 200
            assert valid_strict.json()["org_id"] == "comp_gb_midlands_eng"
        finally:
            settings.auth_mode = prev_mode

        # 4. CORS preflight allows PATCH on localhost:3001
        preflight = client.options(
            "/v1/orders/po_1/status",
            headers={
                "Origin": "http://localhost:3001",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        assert preflight.status_code == 200
        assert "PATCH" in preflight.headers.get("access-control-allow-methods", "")


def test_cache_invalidation_ingestion_jobs_and_readiness(test_db_engine):
    from app.services.cache_service import cache_service

    with TestClient(app) as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "alive"
        assert "X-Request-Id" in live.headers
        assert "X-Process-Time-Ms" in live.headers

        ready = client.get("/health/ready")
        assert ready.status_code == 200
        r_json = ready.json()
        assert r_json["database"]["connected"] is True
        assert r_json["cache"]["backend"] in ("redis", "memory_fallback")
        assert r_json["storage"]["writable"] is True

        # Trigger report twice to confirm cache hit increments
        cache_service.invalidate_prefix("rep:")
        before_hits = cache_service.status()["hits"]
        r1 = client.get("/v1/reports/overview?hs=850152&origin=IN&currency=USD")
        r2 = client.get("/v1/reports/overview?hs=850152&origin=IN&currency=USD")
        assert r1.status_code == 200 and r2.status_code == 200
        after_hits = cache_service.status()["hits"]
        assert after_hits >= before_hits + 1

        # Enqueue background ingestion job & list jobs + cache status
        job_res = client.post(
            "/v1/ingestion/jobs?hs_code=850152&origin=IN",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
        )
        assert job_res.status_code == 200
        job_id = job_res.json()["job_id"]

        jobs_list = client.get("/v1/ingestion/jobs")
        assert jobs_list.status_code == 200
        assert any(j["id"] == job_id for j in jobs_list.json()["items"])


def test_document_vault_upload_bola_and_signed_download(test_db_engine):
    import tempfile
    from app.core.config import settings

    prev_dir = settings.document_storage_dir
    with tempfile.TemporaryDirectory() as tmpdir:
        settings.document_storage_dir = tmpdir
        try:
            with TestClient(app) as client:
                sample_bytes = b"%PDF-1.4\nTradeBridge Test Certificate of Origin\n"

                # 1. Supplier party uploads PDF cleanly to order po_1
                up_ok = client.post(
                    "/v1/documents/upload",
                    headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
                    data={
                        "resource_type": "order",
                        "resource_id": "po_1",
                        "doc_category": "certificate_of_origin",
                    },
                    files={"file": ("coo_in_gb.pdf", sample_bytes, "application/pdf")},
                )
                assert up_ok.status_code == 200
                doc = up_ok.json()
                assert doc["filename"] == "coo_in_gb.pdf"
                assert doc["size_bytes"] == len(sample_bytes)

                # 2. Unrelated org cannot upload OR view order po_1 documents (BOLA 403 / empty)
                up_forbidden = client.post(
                    "/v1/documents/upload",
                    headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
                    data={
                        "resource_type": "order",
                        "resource_id": "po_1",
                        "doc_category": "commercial_invoice",
                    },
                    files={"file": ("evil.pdf", sample_bytes, "application/pdf")},
                )
                assert up_forbidden.status_code == 403

                list_other = client.get(
                    "/v1/documents?resource_type=order&resource_id=po_1",
                    headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
                )
                assert list_other.status_code == 200
                assert list_other.json() == []

                # 3. Buyer counterparty CAN see shared order document
                list_buyer = client.get(
                    "/v1/documents?resource_type=order&resource_id=po_1",
                    headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
                )
                assert list_buyer.status_code == 200
                assert any(d["id"] == doc["id"] for d in list_buyer.json())

                # 4. Disallowed file extension rejected 400
                bad_ext = client.post(
                    "/v1/documents/upload",
                    headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
                    data={"resource_type": "order", "resource_id": "po_1"},
                    files={"file": ("payload.exe", b"MZ", "application/octet-stream")},
                )
                assert bad_ext.status_code == 400

                # 5. Tampered signature fails 403, valid signed URL streams exact bytes
                dl_bad = client.get(f"/v1{doc['signed_download_path']}tamper")
                assert dl_bad.status_code == 403

                dl_ok = client.get(f"/v1{doc['signed_download_path']}")
                assert dl_ok.status_code == 200
                assert dl_ok.content == sample_bytes
                assert dl_ok.headers.get("cache-control") == "no-store"
        finally:
            settings.document_storage_dir = prev_dir


def test_org_user_register_login_dpdp_and_metrics(test_db_engine):
    with TestClient(app) as client:
        no_dpdp = client.post(
            "/v1/auth/register",
            json={
                "email": "nodpdp@midlands.co.uk",
                "password": "StrongPassword!123",
                "full_name": "No Consent",
                "company_name": "Midlands Motion & Gear Ltd",
                "country_iso2": "GB",
                "role": "importer",
                "dpdp_consent": False,
            },
        )
        assert no_dpdp.status_code == 400

        reg_ok = client.post(
            "/v1/auth/register",
            json={
                "email": "buyer.lead@midlands.co.uk",
                "password": "StrongPassword!123",
                "full_name": "Midlands Procurement Lead",
                "company_name": "Midlands Motion & Gear Ltd",
                "country_iso2": "GB",
                "role": "importer",
                "dpdp_consent": True,
            },
        )
        assert reg_ok.status_code == 200
        tok = reg_ok.json()["access_token"]
        new_org = reg_ok.json()["user"]["org_id"]
        assert new_org.startswith("comp_") and new_org != "comp_gb_midlands_eng"

        me = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert me.status_code == 200
        assert me.json()["org_id"] == new_org

        bad_country = client.post(
            "/v1/auth/register",
            json={
                "email": "x@nowhere.example", "password": "StrongPassword!123", "full_name": "Bad Country",
                "company_name": "Nowhere Co", "country_iso2": "ZZ", "role": "importer", "dpdp_consent": True,
            },
        )
        assert bad_country.status_code == 400

        bad_login = client.post(
            "/v1/auth/login",
            json={"email": "buyer.lead@midlands.co.uk", "password": "WrongPassword"},
        )
        assert bad_login.status_code == 401

        good_login = client.post(
            "/v1/auth/login",
            json={"email": "buyer.lead@midlands.co.uk", "password": "StrongPassword!123"},
        )
        assert good_login.status_code == 200
        assert good_login.json()["user"]["email"] == "buyer.lead@midlands.co.uk"

        prom = client.get("/metrics")
        assert prom.status_code == 200
        assert "tradebridge_http_requests_total" in prom.text
        assert "tradebridge_orders_total" in prom.text


def test_quote_accept_to_po_ssrf_webhook_blocking_and_delivery(test_db_engine):
    with TestClient(app) as client:
        # 1. SSRF protection rejects private/metadata webhook endpoints
        ssrf = client.post(
            "/v1/integrations",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={"kind": "webhook", "name": "Metadata Probe", "target": "http://169.254.169.254/latest/meta-data"},
        )
        assert ssrf.status_code == 400

        hook = client.post(
            "/v1/integrations",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={"kind": "webhook", "name": "ERP PO Webhook", "target": "https://erp.midlands-buyer.example/hooks/orders"},
        )
        assert hook.status_code == 200

        # 2. Buyer creates RFQ; Supplier submits confidential quote; Unrelated org cannot accept it
        rfq = client.post(
            "/v1/rfqs",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={
                "buyer_company_id": "comp_gb_midlands_eng",
                "hs_code": "850152",
                "title": "600 IE3 Flange Motors",
                "destination_iso2": "GB",
                "quantity": 600,
                "target_unit_price_usd": 165.0,
                "incoterm": "CIF",
            },
        )
        assert rfq.status_code == 200
        rfq_id = rfq.json()["id"]

        quote = client.post(
            "/v1/quotes",
            headers={"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"},
            json={
                "rfq_id": rfq_id,
                "supplier_company_id": "comp_in_kovai_motors",
                "quoted_unit_price_usd": 164.0,
                "confidential_floor_price_usd": 144.0,
                "incoterm": "CIF",
                "lead_time_days": 18,
                "notes": "Includes UK CETA e-CoO",
            },
        )
        assert quote.status_code == 200
        quote_id = quote.json()["id"]

        forbidden_award = client.post(
            f"/v1/quotes/{quote_id}/accept",
            headers={"X-Org-Id": "comp_de_rhein_ind", "X-Role": "importer"},
            json={},
        )
        assert forbidden_award.status_code == 403

        # 3. Buyer accepts quote -> Purchase Order created + signed webhook dispatched
        award = client.post(
            f"/v1/quotes/{quote_id}/accept",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={"payment_terms": "LC_60_DAYS"},
        )
        assert award.status_code == 200
        a_json = award.json()
        assert a_json["status"] == "po_issued"
        assert a_json["total_contract_value_usd"] == 600 * 164.0
        assert len(a_json["webhook_deliveries"]) >= 1

        # Re-accepting awarded RFQ blocked 409 Conflict
        dup = client.post(
            f"/v1/quotes/{quote_id}/accept",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
            json={},
        )
        assert dup.status_code == 409

        deliveries = client.get(
            "/v1/integrations/deliveries",
            headers={"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"},
        )
        assert deliveries.status_code == 200
        assert any(
            d["event_type"] == "tradebridge.order.created" and d["signature_header"].startswith("t=")
            for d in deliveries.json()
        )


def test_login_throttle_locks_after_repeated_failures(test_db_engine):
    with TestClient(app) as client:
        for _ in range(5):
            r = client.post("/v1/auth/login", json={"email": "victim@example.com", "password": "wrong-password"})
            assert r.status_code == 401
        locked = client.post("/v1/auth/login", json={"email": "victim@example.com", "password": "wrong-password"})
        assert locked.status_code == 429


def test_strict_mode_rejects_default_jwt_secret():
    import pytest
    from app.core.config import Settings

    with pytest.raises(RuntimeError):
        Settings(auth_mode="jwt_strict").assert_auth_config_safe()
    Settings(auth_mode="jwt_strict", jwt_secret="x" * 40).assert_auth_config_safe()
    Settings(auth_mode="demo_headers").assert_auth_config_safe()


def test_opportunity_margin_never_uses_fabricated_cost(test_db_engine):
    def search(origin, **extra):
        with TestClient(app) as client:
            r = client.post(
                "/opportunities/search",
                json={"origin_country": origin, "hs_code": "850152", "quantity": 100, "page": 1, "pageSize": 5, **extra},
            )
        assert r.status_code == 200
        return r.json()["summary"]

    entered = search("IN", exporter_unit_price_usd=120.0)
    assert entered["cost_basis"] == "user_input" and entered["cost_warning"] is None

    proxy = search("DE")  # no product, but Comtrade has Germany's export unit value
    assert proxy["cost_basis"] == "comtrade_origin_export_unit_value"
    assert proxy["cost_warning"]

    missing = search("AE")  # no product and no export observation: no margin invented
    assert missing["cost_basis"] == "missing"
    assert missing["best_margin_pct"] is None


def test_embargoed_market_hidden_by_default_and_origin_share_applied(test_db_engine):
    from app.db.models import BilateralTradeFlow, Country, TradeObservation

    Session = next(iter(app.dependency_overrides.values()))
    gen = Session()
    db = next(gen)
    try:
        db.add(Country(iso2="KP", iso3="PRK", m49_code="408", name="North Korea", flag_emoji="", region="East Asia & Pacific", currency="KPW", fx_to_usd=1.0, standard_vat_pct=0.0, applied_tariff_mean_pct=5.0, import_gdp_pct=10.0, ease_of_entry_score=10.0, last_updated="2026-12-18"))
        db.add(TradeObservation(reporter_iso2="KP", partner_iso2="WLD", flow="IMPORT", hs_code="850152", period="2023", trade_value_usd=9_000_000, net_weight_kg=1_000_000, quantity=50_000, data_status="official", source="UN_COMTRADE_API", source_updated_at="2026-12-18"))
        db.add(BilateralTradeFlow(reporter_iso2="GB", partner_iso2="IN", hs_code="850152", period="2023", trade_value_usd=48_000_000, has_trade=True))
        db.commit()
    finally:
        db.close()

    body = {"origin_country": "IN", "hs_code": "850152", "quantity": 100, "page": 1, "pageSize": 20}
    with TestClient(app) as client:
        hidden = client.post("/opportunities/search", json={**body, "search": ""}).json()
        assert "KP" not in [i["country_iso2"] for i in hidden["items"]]
        assert "KP" in hidden["summary"]["excluded_restricted_countries"]

        shown = client.post("/opportunities/search", json={**body, "include_restricted": True}).json()
        kp = next(i for i in shown["items"] if i["country_iso2"] == "KP")
        assert kp["restriction"]["level"] == "embargo"

        gb = next(i for i in hidden["items"] if i["country_iso2"] == "GB")
        assert gb["origin_trade_status"] == "reported" and gb["origin_share_pct"] == 10.0


def test_validation_and_business_rules(test_db_engine):
    exp = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"}
    imp = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    with TestClient(app) as client:
        # malformed HS code / currency / country are rejected by schema
        assert client.post("/v1/rfqs", headers=imp, json={
            "buyer_company_id": "comp_gb_midlands_eng", "hs_code": "85A152", "title": "bad hs",
            "destination_iso2": "GB", "quantity": 10, "target_unit_price_usd": 5}).status_code == 422
        assert client.post("/v1/rfqs", headers=imp, json={
            "buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "bad dest",
            "destination_iso2": "ZZ", "quantity": 10, "target_unit_price_usd": 5}).status_code == 422
        assert client.post("/opportunities/search", json={"origin_country": "IN", "hs_code": "12"}).status_code == 422
        # weak password
        assert client.post("/auth/register", json={
            "email": "a@b.co", "password": "alllowercase1", "full_name": "A B",
            "company_name": "Acme", "country_iso2": "IN", "dpdp_consent": True}).status_code == 422
        # a company cannot self-approve KYB
        assert client.post("/v1/companies/comp_in_kovai_motors/verify", headers=exp).status_code == 403
        # supplier cannot issue a PO; buyer cannot skip order milestones
        po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors",
              "hs_code": "850152", "destination_iso2": "GB", "quantity": 10, "agreed_unit_price_usd": 100}
        assert client.post("/v1/orders", headers=exp, json=po).status_code == 403
        made = client.post("/v1/orders", headers=imp, json=po)
        assert made.status_code == 200, made.text
        oid = made.json()["id"]
        skip = client.patch(f"/v1/orders/{oid}/status", headers=exp, json={"status": "shipped"})
        assert skip.status_code == 409
        assert client.patch(f"/v1/orders/{oid}/status", headers=imp, json={"status": "coo_in_progress"}).status_code == 403
        assert client.patch(f"/v1/orders/{oid}/status", headers=exp, json={"status": "coo_in_progress"}).status_code == 200


def test_pending_kyb_company_cannot_transact(test_db_engine):
    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "newco@example.com", "password": "Str0ng!Passw0rd", "full_name": "New Co",
            "company_name": "New Co Exports", "country_iso2": "IN", "role": "exporter", "dpdp_consent": True})
        assert reg.status_code == 200, reg.text
        tok = reg.json()["access_token"]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
        org = me.get("org_id") or me.get("organization_id")
        r = client.post("/v1/marketplace/listings", headers={"Authorization": f"Bearer {tok}"}, json={
            "company_id": org, "category": "physical_goods", "subcategory": "motors", "title": "Motors", "price_usd": 10})
        assert r.status_code == 403 and "verification" in r.text.lower()


def test_session_revocation_password_change_and_reset(test_db_engine):
    from app.core.security import make_purpose_token
    from sqlalchemy.orm import sessionmaker

    from app.db.models import OrganizationUser

    SessionLocal = sessionmaker(bind=test_db_engine)

    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "sess@example.com", "password": "Str0ng!Passw0rd", "full_name": "Sess User",
            "company_name": "Sess Co", "country_iso2": "IN", "dpdp_consent": True})
        assert reg.status_code == 200, reg.text
        h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        assert client.get("/auth/me", headers=h).status_code == 200
        # change password signs out the old token and returns a fresh one
        bad = client.post("/auth/change-password", headers=h, json={"current_password": "nope", "new_password": "An0ther!Passw0rd"})
        assert bad.status_code == 403
        ch = client.post("/auth/change-password", headers=h, json={"current_password": "Str0ng!Passw0rd", "new_password": "An0ther!Passw0rd"})
        assert ch.status_code == 200
        assert client.get("/auth/me", headers=h).status_code == 401  # old session revoked
        h2 = {"Authorization": f"Bearer {ch.json()['access_token']}"}
        assert client.get("/auth/me", headers=h2).status_code == 200
        # logout revokes
        assert client.post("/auth/logout", headers=h2).status_code == 200
        assert client.get("/auth/me", headers=h2).status_code == 401
        # reset request never reveals whether the email exists
        a = client.post("/auth/password-reset/request", json={"email": "sess@example.com"}).json()
        b = client.post("/auth/password-reset/request", json={"email": "ghost@example.com"}).json()
        assert a == b
        # reset token is single use
        with SessionLocal() as db:
            user = db.query(OrganizationUser).filter(OrganizationUser.email == "sess@example.com").first()
            tok = make_purpose_token("reset_password", user, 600)
        assert client.post("/auth/password-reset/confirm", json={"token": tok, "new_password": "Br4nd!NewPassw0rd"}).status_code == 200
        assert client.post("/auth/password-reset/confirm", json={"token": tok, "new_password": "Br4nd!NewPassw0rd2"}).status_code == 400
        login = client.post("/auth/login", json={"email": "sess@example.com", "password": "Br4nd!NewPassw0rd"})
        assert login.status_code == 200


def test_tariff_resolution_prefers_real_mfn_over_country_mean(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import MfnTariff, PreferentialTariff
    from app.services.landed_cost import resolve_effective_tariff_with_meta

    db = sessionmaker(bind=test_db_engine)()
    try:
        # no curated row for FR->JP on this code: falls back to the destination's country mean
        _, eff, _, _, elig, status, *_ = resolve_effective_tariff_with_meta(db, "FR", "JP", "090111", True)
        assert elig == "mfn_country_mean_fallback" and status == "official_fallback"

        db.add(MfnTariff(importer_iso2="JP", hs_code="090111", year=2023, avg_pct=0.0, min_pct=0.0, max_pct=0.0))
        db.add(MfnTariff(importer_iso2="JP", hs_code="300490", year=2023, avg_pct=4.0, min_pct=0.0, max_pct=6.0))
        db.add(PreferentialTariff(importer_iso2="JP", exporter_iso2="IN", hs_code="300490", year=2023,
                                  tariff_type="PREF", avg_pct=1.5, min_pct=0.0, max_pct=3.0))
        db.commit()
        db.info.clear()  # lookups are memoised per request; this test spans several "requests"
        mfn, eff, name, status_ag, elig, *_ = resolve_effective_tariff_with_meta(db, "FR", "JP", "090111", True)
        assert (mfn, eff, elig) == (0.0, 0.0, "mfn_applied_hs6_average")
        # cached preferential lane lowers the effective duty only when preferences are requested
        mfn, eff, name, status_ag, elig, *_ = resolve_effective_tariff_with_meta(db, "IN", "JP", "300490", True)
        assert (mfn, eff, status_ag) == (4.0, 1.5, "in_force") and "Preferential" in name
        db.info.clear()
        mfn, eff, *_ = resolve_effective_tariff_with_meta(db, "IN", "JP", "300490", False)
        assert (mfn, eff) == (4.0, 4.0)
    finally:
        db.close()


def test_cross_tenant_access_is_denied_everywhere(test_db_engine):
    gb = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    outsider = {"X-Org-Id": "comp_us_heartland_mfg", "X-Role": "importer"}
    with TestClient(app) as client:
        # create an order only GB/Kovai are party to
        po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors",
              "hs_code": "850152", "destination_iso2": "GB", "quantity": 5, "agreed_unit_price_usd": 100}
        oid = client.post("/v1/orders", headers=gb, json=po).json()["id"]
        # outsider cannot see it in listings, nor modify it
        listed = client.get("/v1/orders", headers=outsider).json()
        ids = {o["id"] for o in listed.get("items", listed.get("orders", []))}
        assert oid not in ids
        assert client.patch(f"/v1/orders/{oid}/status", headers=outsider, json={"status": "coo_in_progress"}).status_code == 403
        assert client.post(f"/v1/orders/{oid}/documents", headers=outsider,
                           json={"document_name": "bill_of_lading", "status": "ready"}).status_code == 403
        # outsider cannot accept quotes on GB's RFQ, nor read its quotes, nor impersonate GB to create RFQs/orders
        quotes = client.get("/v1/rfqs/rfq_gb_motors_01/quotes", headers=gb).json()
        assert quotes
        assert client.post(f"/v1/quotes/{quotes[0]['id']}/accept", headers=outsider).status_code == 403
        assert client.get("/v1/rfqs/rfq_gb_motors_01/quotes", headers=outsider).status_code == 403
        assert client.post("/v1/rfqs", headers=outsider, json={
            "buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "spoof",
            "destination_iso2": "GB", "quantity": 1, "target_unit_price_usd": 1}).status_code == 403
        assert client.post("/v1/orders", headers=outsider, json=po).status_code == 403
        # private resources are scoped to the caller's org
        assert client.post("/v1/reports/saved", headers=gb, json={"name": "private", "config_json": {}}).status_code in (200, 201)
        names = {r["name"] for r in client.get("/v1/reports/saved", headers=outsider).json()}
        assert "private" not in names
        # internals and admin actions are not open to ordinary tenants
        assert client.post("/v1/ingestion/prefetch", headers=outsider).status_code == 403
        assert client.get("/v1/audit-logs", headers=outsider).status_code == 200
        logs = client.get("/v1/audit-logs", headers=outsider).json()
        assert all(l.get("tenant_id", "comp_us_heartland_mfg") == "comp_us_heartland_mfg" for l in logs)


def test_upload_content_must_match_declared_type():
    import pytest
    from fastapi import HTTPException

    from app.services.storage_service import validate_upload_file

    validate_upload_file("ok.pdf", "application/pdf", b"%PDF-1.7 body")
    with pytest.raises(HTTPException):
        validate_upload_file("fake.pdf", "application/pdf", b"MZ\x90\x00 this is an exe")
    with pytest.raises(HTTPException):
        validate_upload_file("fake.png", "image/png", b"<html><script>alert(1)</script>")
    with pytest.raises(HTTPException):
        validate_upload_file("data.csv", "text/csv", b"a,b\n1,\x00\x01")


def test_alert_rules_evaluate_and_are_tenant_scoped(test_db_engine):
    exp = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter", "X-User-Id": "usr_kovai_01"}
    other = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    with TestClient(app) as client:
        bad = client.post("/v1/alerts", headers=exp, json={"name": "x", "kind": "tariff_below", "destination_iso2": "GB", "hs_code": "850152"})
        assert bad.status_code == 422  # needs origin + threshold
        ok = client.post("/v1/alerts", headers=exp, json={
            "name": "UK motor duty drops", "kind": "tariff_below", "destination_iso2": "GB",
            "origin_iso2": "IN", "hs_code": "850152", "threshold": 99})
        assert ok.status_code == 200, ok.text
        a = ok.json()
        assert a["triggered"] is True and a["current_value"] is not None  # any real duty is below 99%
        low = client.post("/v1/alerts", headers=exp, json={
            "name": "never", "kind": "tariff_above", "destination_iso2": "GB",
            "origin_iso2": "IN", "hs_code": "850152", "threshold": 99}).json()
        assert low["triggered"] is False
        rs = client.post("/v1/alerts", headers=exp, json={"name": "GB status", "kind": "restriction_change", "destination_iso2": "GB"})
        assert rs.status_code == 200 and rs.json()["triggered"] is False
        mails = []
        import app.services.alerts as _r
        _orig = _r.send_email
        _r.send_email = lambda to, subj, body: mails.append(to) or True
        try:
            before = client.get("/v1/alerts", headers=exp).json()
            assert mails == []  # GET is read-only and never sends mail
            ev = client.post("/v1/alerts/evaluate", headers=exp).json()
            assert ev["evaluated"] >= 1
            client.post("/v1/alerts/evaluate", headers=exp)
        finally:
            _r.send_email = _orig
        mine = client.get("/v1/alerts", headers=exp).json()
        assert len(mine) == 3
        assert client.get("/v1/alerts", headers=other).json() == []
        assert client.delete(f"/v1/alerts/{a['id']}", headers=other).status_code == 403
        assert client.delete(f"/v1/alerts/{a['id']}", headers=exp).status_code == 200


def _email_alert(db, rule_id, **kw):
    """An untriggered rule whose condition is already true, so the next check must fire it."""
    from app.db.models import AlertRule, OrganizationUser

    if not db.get(OrganizationUser, "usr_alert_owner"):
        db.add(OrganizationUser(id="usr_alert_owner", org_id="comp_in_kovai_motors", email="alerts@example.test", full_name="A",
                                password_hash="x", role="exporter", is_active=True))
    db.add(AlertRule(id=rule_id, tenant_id="comp_in_kovai_motors", user_id="usr_alert_owner", name=rule_id, kind="tariff_below",
                     hs_code="850152", origin_iso2="IN", destination_iso2="GB", threshold=99, channel="email",
                     last_state={"triggered": False}, **kw))
    db.commit()


@pytest.fixture
def alert_db(test_db_engine, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import AlertRule, Notification, OrganizationUser
    from app.services import alerts

    Session = sessionmaker(bind=test_db_engine, autoflush=False)
    mails = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, body: mails.append((to, subject)) or True)
    yield Session, mails
    with Session() as db:
        db.query(AlertRule).delete()
        db.query(Notification).filter(Notification.kind == "alert").delete()
        db.query(OrganizationUser).filter(OrganizationUser.id == "usr_alert_owner").delete()
        db.commit()


def test_alert_sweep_delivers_once_without_a_user_request(alert_db):
    from datetime import timedelta

    from app.db.models import AlertRule, Notification
    from app.services.alerts import sweep

    Session, mails = alert_db
    with Session() as db:
        db.query(AlertRule).delete()
        _email_alert(db, "alr_due")
        _email_alert(db, "alr_recent", checked_at=datetime.now(timezone.utc))
        _email_alert(db, "alr_off", is_active=False)
    assert sweep(Session, timedelta(hours=1)) == {"checked": 1, "triggered": 1, "failed": 0}
    assert mails == [("alerts@example.test", "TradeBridge alert: alr_due")]
    assert sweep(Session, timedelta(hours=1))["checked"] == 0  # just checked, so not due
    with Session() as db:
        db.get(AlertRule, "alr_recent").is_active = False
        db.commit()
        assert db.query(Notification).filter(Notification.kind == "alert").count() == 1
    assert sweep(Session, timedelta(0)) == {"checked": 1, "triggered": 0, "failed": 0}  # still triggered: no repeat
    assert len(mails) == 1


def test_overlapping_alert_checks_send_one_email(alert_db):
    from app.db.models import AlertRule
    from app.services.alerts import check_rule

    Session, mails = alert_db
    for rule_id, checked_at in (("alr_race_new", None), ("alr_race_old", datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=timezone.utc))):
        mails.clear()
        with Session() as db:
            _email_alert(db, rule_id, checked_at=checked_at)
        with Session() as a, Session() as b:
            rule_a, rule_b = a.get(AlertRule, rule_id), b.get(AlertRule, rule_id)  # both read before either writes
            assert check_rule(a, rule_a) is True
            assert check_rule(b, rule_b) is False
        assert len(mails) == 1


def test_mail_outage_does_not_stop_other_alerts(alert_db, monkeypatch):
    from datetime import timedelta

    from app.db.models import AlertRule, Notification
    from app.services import alerts

    Session, _mails = alert_db

    def down(*_a):
        raise TimeoutError("mail provider down")

    monkeypatch.setattr(alerts, "send_email", down)
    with Session() as db:
        db.query(AlertRule).delete()
        _email_alert(db, "alr_1")
        _email_alert(db, "alr_2")
    assert alerts.sweep(Session, timedelta(0)) == {"checked": 2, "triggered": 2, "failed": 0}
    with Session() as db:
        assert db.query(Notification).filter(Notification.kind == "alert").count() == 2


def test_demo_dataset_is_schema_valid_flagged_and_seedable(tmp_path):
    import json

    import pytest
    from pydantic import ValidationError
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db.database import Base
    from app.db.models import Company, OrganizationUser, TradeOrder
    from app.services.demo_data import DATASET_PATH, DemoDataset, load_demo_dataset, seed_demo

    ds = load_demo_dataset()
    assert all(c.data_provenance == "DEMO_FICTIONAL" for c in ds.companies)

    # the schema rejects corrupted fixtures: bad HS code, unknown reference, wrong order total
    raw = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    bad = json.loads(json.dumps(raw))
    bad["rfqs"][0]["hs_code"] = "85A"
    with pytest.raises(ValidationError):
        DemoDataset.model_validate(bad)
    bad = json.loads(json.dumps(raw))
    bad["orders"][0]["buyer_company_id"] = "comp_missing"
    with pytest.raises(ValidationError):
        DemoDataset.model_validate(bad)
    bad = json.loads(json.dumps(raw))
    bad["orders"][0]["total_contract_value_usd"] += 5
    with pytest.raises(ValidationError):
        DemoDataset.model_validate(bad)

    eng = create_engine(f"sqlite:///{tmp_path/'demo.db'}")
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    added = seed_demo(db, "Tmp!Passw0rd-for-test")
    assert added["companies"] == 7 and added["users"] == 4
    assert seed_demo(db, "x") == {}  # idempotent: never duplicates
    assert {c.data_provenance for c in db.query(Company)} == {"DEMO_FICTIONAL"}
    assert db.query(TradeOrder).count() == 3
    assert all(u.password_hash and "Tmp!Passw0rd" not in u.password_hash for u in db.query(OrganizationUser))
    db.close()


def test_embargoed_destinations_are_blocked_and_sectoral_ones_warn(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country

    db = sessionmaker(bind=test_db_engine)()
    for iso2, iso3, name in (("KP", "PRK", "North Korea"), ("RU", "RUS", "Russia")):
        if not db.query(Country).filter(Country.iso2 == iso2).first():
            db.add(Country(iso2=iso2, iso3=iso3, m49_code="408" if iso2 == "KP" else "643", name=name, flag_emoji="", region="Other",
                           currency="USD", fx_to_usd=1.0, standard_vat_pct=0.0, applied_tariff_mean_pct=5.0, import_gdp_pct=20.0,
                           ease_of_entry_score=10.0, last_updated="2026-12-18"))
    db.commit()
    db.close()
    imp = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    body = {"buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "Screening test", "quantity": 10, "target_unit_price_usd": 5}
    with TestClient(app) as client:
        blocked = client.post("/v1/rfqs", headers=imp, json={**body, "destination_iso2": "KP"})
        assert blocked.status_code == 422 and "blocked" in blocked.text.lower() and "not legal advice" in blocked.text.lower()
        warned = client.post("/v1/rfqs", headers=imp, json={**body, "destination_iso2": "RU"})
        assert warned.status_code == 200
        assert warned.json()["restriction_warning"]["level"] == "sectoral"
        clean = client.post("/v1/rfqs", headers=imp, json={**body, "destination_iso2": "GB"})
        assert clean.status_code == 200 and clean.json()["restriction_warning"] is None
        po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152",
              "destination_iso2": "KP", "quantity": 1, "agreed_unit_price_usd": 1}
        assert client.post("/v1/orders", headers=imp, json=po).status_code == 422


def test_advisor_llm_wording_is_opt_in_grounded_and_fails_soft(test_db_engine, monkeypatch):
    from app.services import llm

    seen = {}

    def fake_ask(question, facts, timeout=45.0):
        seen["facts"], seen["question"] = facts, question
        return "Worded answer from facts."

    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "llm@example.com", "password": "Str0ng!Passw0rd", "full_name": "Llm User",
            "company_name": "Llm Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        bearer = {"Authorization": f"Bearer {reg['access_token']}"}
        body = {"question": "Which market should I target for motors?", "origin_country": "IN", "hs_code": "850152"}

        # no key configured: deterministic for everyone
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        assert client.post("/v1/advisor/ask", json=body, headers=bearer).json()["engine"] == "deterministic"

        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setattr(llm, "ask", fake_ask)
        anon = client.post("/v1/advisor/ask", json=body).json()
        assert anon["engine"] == "deterministic"  # anonymous users never trigger paid LLM calls
        signed = client.post("/v1/advisor/ask", json=body, headers=bearer).json()
        assert signed["engine"] == llm.model_name() and signed["answer"] == "Worded answer from facts."
        assert "850152" in seen["facts"] and "Cited records" in seen["facts"]  # grounded in retrieved records
        assert "Llm Co" not in seen["facts"] and "llm@example.com" not in seen["facts"]  # no account data leaves

        monkeypatch.setattr(llm, "ask", lambda *a, **k: None)  # provider down: fall back, don't fail
        fallback = client.post("/v1/advisor/ask", json=body, headers=bearer)
        assert fallback.status_code == 200 and fallback.json()["engine"] == "deterministic"


def test_trade_outlook_projection_is_transparent_extrapolation(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import TradeObservation

    db = sessionmaker(bind=test_db_engine)()
    for year, val in ((2022, 100e6), (2023, 110e6), (2024, 121e6)):
        db.add(TradeObservation(reporter_iso2="AE", partner_iso2="WLD", flow="IMPORT", hs_code="720851", period=str(year),
                                trade_value_usd=val, net_weight_kg=val / 10, quantity=0.0, quantity_unit="kg", yoy_growth_pct=10.0,
                                supplier_concentration_hhi=0.2, import_dependency_pct=50.0, version=7, is_active=True,
                                data_status="official", source="TEST", source_id="TEST"))
    db.commit()
    db.close()
    with TestClient(app) as client:
        res = client.get("/v1/trade/outlook?hs_code=720851&destination=AE")
        assert res.status_code == 200, res.text
        d = res.json()
        assert [h["year"] for h in d["history"]] == [2022, 2023, 2024]
        p1, p2 = d["projection"]
        assert p1["year"] == 2025 and abs(p1["value_usd"] - 133.1e6) < 0.2e6 and abs(p2["value_usd"] - 146.4e6) < 0.3e6
        assert p1["low_usd"] <= p1["value_usd"] <= p1["high_usd"]
        assert "Not a forecast" in d["projection_method"]
        assert d["projection_confidence"] == "low"  # only 3 years of history
        assert client.get("/v1/trade/outlook?hs_code=720851&destination=ZZ").status_code == 404
        assert client.get("/v1/trade/outlook?hs_code=72&destination=AE").status_code == 422


def test_rate_limiter_returns_429_with_retry_after_and_heavy_tier():
    from starlette.requests import Request

    from app.core.security import InMemoryRateLimiter

    def req(path):
        return Request({"type": "http", "method": "GET", "path": path, "headers": [], "client": ("9.9.9.9", 1), "query_string": b""})

    rl = InMemoryRateLimiter(max_per_minute=100, heavy_per_minute=3)
    assert [rl.check(req("/v1/opportunities/search")) for _ in range(3)] == [None, None, None]
    wait = rl.check(req("/v1/opportunities/search"))
    assert wait is not None and 1 <= wait <= 61
    assert rl.check(req("/v1/countries")) is None  # cheap endpoints keep their own, larger budget


def test_team_invitations_join_the_same_org_once_and_removal_revokes():
    with TestClient(app) as client:
        owner = client.post("/auth/register", json={
            "email": "owner@teamco.example", "password": "Str0ng!Passw0rd", "full_name": "Owner One",
            "company_name": "Team Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        oh = {"Authorization": f"Bearer {owner['access_token']}"}
        inv = client.post("/team/invitations", headers=oh, json={"email": "mate@teamco.example"})
        assert inv.status_code == 200, inv.text
        link = inv.json()["dev_link"]
        token = link.split("accept_invite=")[1]
        body = {"token": token, "password": "Str0ng!Passw0rd", "full_name": "Team Mate", "dpdp_consent": True}
        assert client.post("/auth/accept-invitation", json={**body, "token": token[:-4] + "AAAA"}).status_code == 400  # tampered
        joined = client.post("/auth/accept-invitation", json=body)
        assert joined.status_code == 200 and joined.json()["user"]["org_id"] == owner["user"]["org_id"]
        assert client.post("/auth/accept-invitation", json=body).status_code == 409  # single use
        mh = {"Authorization": f"Bearer {joined.json()['access_token']}"}
        assert client.post("/team/invitations", headers=mh, json={"email": "x@teamco.example"}).status_code == 403  # not owner
        assert len(client.get("/team", headers=oh).json()) == 2
        assert client.delete(f"/team/{joined.json()['user']['id']}", headers=oh).status_code == 200
        assert client.get("/auth/me", headers=mh).status_code == 401  # removed member's session is dead


def test_kyb_review_workflow_submit_reject_resubmit_approve():
    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "kyb@flow.example", "password": "Str0ng!Passw0rd", "full_name": "Kyb Flow",
            "company_name": "Flow Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        org = reg["user"]["org_id"]
        h = {"Authorization": f"Bearer {reg['access_token']}"}
        assert client.post(f"/companies/{org}/kyb/submit", headers=h).status_code == 422  # no document yet
        pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
        up = client.post("/documents/upload", headers=h, data={"resource_type": "company", "resource_id": org, "doc_category": "kyb_registration"},
                         files={"file": ("registration.pdf", pdf, "application/pdf")})
        assert up.status_code == 200, up.text
        assert client.post(f"/companies/{org}/kyb/submit", headers=h).json()["status"] == "kyb_submitted"
        assert client.post(f"/companies/{org}/kyb/submit", headers=h).status_code == 409
        assert client.get("/admin/kyb/queue", headers=h).status_code == 403
        queue = client.get("/admin/kyb/queue", headers=admin).json()
        assert any(q["company_id"] == org and q["documents"] for q in queue)
        assert client.post(f"/admin/kyb/{org}/decision", headers=h, json={"approve": True}).status_code == 403
        assert client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": False, "note": ""}).status_code == 422
        rej = client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": False, "note": "Certificate is unreadable"}).json()
        assert rej["status"] == "kyb_rejected" and rej["last_decision"]["note"] == "Certificate is unreadable"
        assert client.post(f"/companies/{org}/kyb/submit", headers=h).json()["status"] == "kyb_submitted"  # fix and resubmit
        ok = client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": True}).json()
        assert ok["status"] == "verified_kyb"
        assert client.get("/auth/me", headers=h).json()["can_transact"] is True


def test_route_options_are_indicative_and_flag_landlocked_and_missing_modes(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country
    from app.services.routes_service import haversine_km

    assert abs(haversine_km(28.6353, 77.225, 52.5235, 13.4115) - 5900) < 150  # Delhi - Berlin
    db = sessionmaker(bind=test_db_engine)()
    for iso2, lat, lon in (("IN", 28.6353, 77.225), ("DE", 52.5235, 13.4115), ("AE", 24.4764, 54.3705)):
        db.query(Country).filter(Country.iso2 == iso2).update({"latitude": lat, "longitude": lon})
    if not db.query(Country).filter(Country.iso2 == "CH").first():
        db.add(Country(iso2="CH", iso3="CHE", m49_code="756", name="Switzerland", flag_emoji="", region="Europe & Central Asia", currency="CHF",
                       fx_to_usd=1.1, standard_vat_pct=8.1, applied_tariff_mean_pct=2.0, import_gdp_pct=50.0, ease_of_entry_score=90.0,
                       latitude=46.948, longitude=7.448, last_updated="2026-12-18"))
    db.commit()
    db.close()
    with TestClient(app) as client:
        d = client.get("/v1/routes/options?origin=IN&destination=DE").json()
        sea, air, land = d["options"]
        assert 5500 < d["great_circle_km"] < 6300
        assert sea["transit_days"]["min"] > air["transit_days"]["max"]  # sea is slower than air
        assert air["transit_days"]["min"] >= 2
        assert land["mode"] == "ROAD" and land["available"] is False and "do not share a land border" in land["notes"][0]
        assert "Indicative" in d["method"]
        ch = client.get("/v1/routes/options?origin=IN&destination=CH").json()
        assert ch["destination"]["landlocked"] is True and "no coast" in ch["options"][0]["notes"][0]
        assert client.get("/v1/routes/options?origin=IN&destination=IN").status_code == 422
        assert client.get("/v1/routes/options?origin=IN&destination=ZZ").status_code == 404


def test_legacy_verify_needs_review_and_kyb_can_be_revoked_and_parties_are_screened(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Company, Country

    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "legacy@flow.example", "password": "Str0ng!Passw0rd", "full_name": "Legacy Flow",
            "company_name": "Legacy Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        org = reg["user"]["org_id"]
        # old endpoint can no longer approve a company that never submitted documents
        assert client.post(f"/companies/{org}/verify", headers=admin).status_code == 409
        db = sessionmaker(bind=test_db_engine)()
        db.query(Company).filter(Company.id == org).update({"verification_status": "kyb_submitted"})
        db.commit()
        assert client.post(f"/companies/{org}/verify", headers=admin).json()["verification_status"] == "verified_kyb"
        h = {"Authorization": f"Bearer {reg['access_token']}"}
        assert client.get("/auth/me", headers=h).json()["can_transact"] is True
        # revoke
        assert client.post(f"/admin/kyb/{org}/revoke", headers=h, json={"approve": False, "note": "fraud suspected"}).status_code == 403
        assert client.post(f"/admin/kyb/{org}/revoke", headers=admin, json={"approve": False, "note": ""}).status_code == 422
        assert client.post(f"/admin/kyb/{org}/revoke", headers=admin, json={"approve": False, "note": "fraud suspected"}).json()["status"] == "kyb_revoked"
        assert client.get("/auth/me", headers=h).json()["can_transact"] is False
        # a verified company based in an embargoed country still cannot transact
        if not db.query(Country).filter(Country.iso2 == "KP").first():
            db.add(Country(iso2="KP", iso3="PRK", m49_code="408", name="North Korea", flag_emoji="", region="Other", currency="USD", fx_to_usd=1.0,
                           standard_vat_pct=0.0, applied_tariff_mean_pct=5.0, import_gdp_pct=20.0, ease_of_entry_score=10.0, last_updated="2026-12-18"))
        db.query(Company).filter(Company.id == org).update({"verification_status": "verified_kyb", "country_iso2": "KP", "sanctions_status": "clear"})
        db.commit()
        db.close()
        body = {"buyer_company_id": org, "hs_code": "850152", "title": "x1x", "quantity": 5, "target_unit_price_usd": 5, "destination_iso2": "GB"}
        blocked = client.post("/rfqs", headers=h, json=body)
        assert blocked.status_code == 422 and "blocked" in blocked.text.lower()


def test_refresh_cannot_extend_a_session_past_the_absolute_limit(monkeypatch):
    from app.core.config import settings

    with TestClient(app) as client:
        reg = client.post("/auth/register", json={
            "email": "age@flow.example", "password": "Str0ng!Passw0rd", "full_name": "Age Flow",
            "company_name": "Age Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        h = {"Authorization": f"Bearer {reg['access_token']}"}
        first = client.post("/auth/refresh", headers=h)
        assert first.status_code == 200
        h2 = {"Authorization": f"Bearer {first.json()['access_token']}"}
        monkeypatch.setattr(settings, "session_max_age_sec", 0)
        late = client.post("/auth/refresh", headers=h2)
        assert late.status_code == 401 and "maximum length" in late.text


def test_freight_estimate_depends_on_origin_not_just_destination(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country

    db = sessionmaker(bind=test_db_engine)()
    for iso2, lat, lon in (("IN", 28.6353, 77.225), ("DE", 52.5235, 13.4115), ("US", 38.8895, -77.032)):
        db.query(Country).filter(Country.iso2 == iso2).update({"latitude": lat, "longitude": lon})
    db.commit()
    db.close()

    def freight(origin):
        with TestClient(app) as client:
            r = client.post("/v1/landed-cost/calculate", json={"origin_country": origin, "destination_country": "DE", "hs_code": "850152",
                                                              "quantity": 1000, "unit_factory_cost_usd": 100, "unit_weight_kg": 10, "incoterm": "CIF"}).json()
        line = next(i for i in r["line_items"] if i["component"].startswith("International"))
        return line["total_usd"], r["warnings"]

    from_in, _ = freight("IN")
    from_us, warns = freight("US")
    assert from_us != from_in
    assert any("scaled" in w for w in warns)


def test_removed_teammate_can_be_reinvited():
    with TestClient(app) as client:
        owner = client.post("/auth/register", json={"email": "o@reinvite.example", "password": "Str0ng!Passw0rd", "full_name": "Owner",
                                                    "company_name": "Reinvite Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        oh = {"Authorization": f"Bearer {owner['access_token']}"}

        def join(email):
            tok = client.post("/team/invitations", headers=oh, json={"email": email}).json()["dev_link"].split("accept_invite=")[1]
            return client.post("/auth/accept-invitation", json={"token": tok, "password": "Str0ng!Passw0rd", "full_name": "Mate", "dpdp_consent": True})

        first = join("m@reinvite.example")
        assert first.status_code == 200
        uid = first.json()["user"]["id"]
        assert client.delete(f"/team/{uid}", headers=oh).status_code == 200
        again = join("m@reinvite.example")
        assert again.status_code == 200 and again.json()["user"]["id"] == uid  # same account, reactivated
        assert len(client.get("/team", headers=oh).json()) == 2


def test_real_organizations_cannot_trade_with_fictional_demo_profiles(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Company

    with TestClient(app) as client:
        reg = client.post("/auth/register", json={"email": "real@mix.example", "password": "Str0ng!Passw0rd", "full_name": "Real Co",
                                                  "company_name": "Real Buyer", "country_iso2": "GB", "dpdp_consent": True}).json()
        org = reg["user"]["org_id"]
        db = sessionmaker(bind=test_db_engine)()
        db.query(Company).filter(Company.id == org).update({"verification_status": "verified_kyb", "sanctions_status": "clear"})
        db.query(Company).filter(Company.id == "comp_in_kovai_motors").update({"data_provenance": "DEMO_FICTIONAL", "verification_status": "verified_kyb"})
        db.commit()
        db.close()
        h = {"Authorization": f"Bearer {reg['access_token']}"}
        po = {"buyer_company_id": org, "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152",
              "destination_iso2": "GB", "quantity": 1, "agreed_unit_price_usd": 1}
        res = client.post("/orders", headers=h, json=po)
        assert res.status_code == 422 and "demo" in res.text.lower()


def test_large_orders_need_the_organization_owner(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Company

    with TestClient(app) as client:
        owner = client.post("/auth/register", json={"email": "own@big.example", "password": "Str0ng!Passw0rd", "full_name": "Owner",
                                                    "company_name": "Big Buyer", "country_iso2": "GB", "dpdp_consent": True}).json()
        org = owner["user"]["org_id"]
        oh = {"Authorization": f"Bearer {owner['access_token']}"}
        tok = client.post("/team/invitations", headers=oh, json={"email": "mate@big.example"}).json()["dev_link"].split("accept_invite=")[1]
        mate = client.post("/auth/accept-invitation", json={"token": tok, "password": "Str0ng!Passw0rd", "full_name": "Mate", "dpdp_consent": True}).json()
        mh = {"Authorization": f"Bearer {mate['access_token']}"}
        db = sessionmaker(bind=test_db_engine)()
        db.query(Company).filter(Company.id == org).update({"verification_status": "verified_kyb", "sanctions_status": "clear"})
        db.query(Company).filter(Company.id == "comp_in_kovai_motors").update({"data_provenance": "SELF_REGISTERED", "verification_status": "verified_kyb"})
        db.commit()
        db.close()
        po = {"buyer_company_id": org, "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152", "destination_iso2": "GB",
              "quantity": 1000, "agreed_unit_price_usd": 100}  # $100,000
        denied = client.post("/orders", headers=mh, json=po)
        assert denied.status_code == 403 and "owner" in denied.text
        assert client.post("/orders", headers=oh, json=po).status_code == 200
        small = client.post("/orders", headers=mh, json={**po, "quantity": 10})
        assert small.status_code == 200


def test_hs_translation_between_editions_and_helpful_rejection(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import HsConcordance

    db = sessionmaker(bind=test_db_engine)()
    db.add_all([HsConcordance(hs2022="850152", hs2017="850151"), HsConcordance(hs2022="850152", hs2017="850152")])
    db.commit()
    db.close()
    with TestClient(app) as client:
        up = client.get("/v1/hs/translate?code=850151").json()
        assert up["as_hs2022"] == ["850152"] and up["in_current_reference_list"] is False
        assert client.get("/v1/hs/translate?code=85").status_code == 422
        imp = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
        res = client.post("/v1/rfqs", headers=imp, json={"buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850151", "title": "Old code",
                                                       "quantity": 5, "target_unit_price_usd": 5, "destination_iso2": "GB"})
        assert res.status_code == 422 and "HS2017" in res.text and "850152" in res.text


def test_sanctions_name_screening_flags_for_review_and_needs_a_reasoned_override(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import SanctionsEntry
    from app.services.sanctions_screening import normalize, reset_cache, screen_name

    assert normalize("Acme Trading Co., Ltd.") == "acme trading"
    db = sessionmaker(bind=test_db_engine)()
    db.add(SanctionsEntry(source="OFAC_SDN", source_uid="1", name="BLACKROCK SHIPPING LLC", name_norm=normalize("BLACKROCK SHIPPING LLC"), programs="TEST"))
    db.commit()
    reset_cache()
    assert screen_name(db, "Blackrock Shipping Limited")[0]["exact"] is True
    assert screen_name(db, "Kovai Precision Drives") == []
    db.add_all([SanctionsEntry(source="OFAC_SDN", source_uid="2", name="BANK MELLAT", name_norm=normalize("BANK MELLAT"), programs="TEST"),
                SanctionsEntry(source="OFAC_SDN", source_uid="3", name="ROSOBORONEXPORT JSC", name_norm=normalize("ROSOBORONEXPORT JSC"), programs="TEST")])
    db.commit()
    reset_cache()
    assert screen_name(db, "Bank Melat Trading")[0]["listed_name"] == "BANK MELLAT"      # misspelt word plus extra words
    assert screen_name(db, "Rosoboronexport Trading House")[0]["partial_name"] is True    # distinctive word inside a longer name
    assert screen_name(db, "Bank of Commerce Ltd") == [] and screen_name(db, "National Bank of India") == []  # generic words alone never match
    db.close()
    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    with TestClient(app) as client:
        reg = client.post("/auth/register", json={"email": "ship@sanc.example", "password": "Str0ng!Passw0rd", "full_name": "Ship Owner",
                                                  "company_name": "Blackrock Shipping Ltd", "country_iso2": "GB", "dpdp_consent": True}).json()
        org, h = reg["user"]["org_id"], {"Authorization": f"Bearer {reg['access_token']}"}
        pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
        client.post("/documents/upload", headers=h, data={"resource_type": "company", "resource_id": org, "doc_category": "kyb_registration"},
                    files={"file": ("reg.pdf", pdf, "application/pdf")})
        snap = client.post(f"/companies/{org}/kyb/submit", headers=h).json()
        assert snap["sanctions_hits"] and snap["sanctions_hits"][0]["list"] == "OFAC_SDN"
        assert client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": True, "note": ""}).status_code == 409
        ok = client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": True, "note": "Different company: UK registered 2009, checked Companies House"})
        assert ok.status_code == 200 and ok.json()["status"] == "verified_kyb"


def test_order_cancel_before_production_dispute_after_and_admin_resolution():
    buyer = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    supplier = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"}
    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152",
          "destination_iso2": "GB", "quantity": 2, "agreed_unit_price_usd": 10}
    with TestClient(app) as client:
        a = client.post("/orders", headers=buyer, json=po).json()["id"]
        assert client.post(f"/orders/{a}/cancel", headers=buyer, json={"reason": "no"}).status_code == 422  # reason too short
        assert client.post(f"/orders/{a}/cancel", headers=buyer, json={"reason": "Ordered by mistake"}).json()["status"] == "cancelled"
        assert client.post(f"/orders/{a}/cancel", headers=buyer, json={"reason": "Ordered by mistake"}).status_code == 409

        b = client.post("/orders", headers=buyer, json=po).json()["id"]
        assert client.post(f"/orders/{b}/dispute", headers=buyer, json={"reason": "Goods not made yet"}).status_code == 409
        assert client.patch(f"/orders/{b}/status", headers=supplier, json={"status": "coo_in_progress"}).status_code == 200
        assert "dispute" in client.post(f"/orders/{b}/cancel", headers=buyer, json={"reason": "Changed my mind"}).text
        assert client.post(f"/orders/{b}/dispute", headers=buyer, json={"reason": "Spec differs from the PO"}).json()["status"] == "disputed"
        assert client.patch(f"/orders/{b}/status", headers=supplier, json={"status": "shipped"}).status_code == 409  # frozen
        assert client.post(f"/admin/orders/{b}/resolve", headers=buyer, json={"outcome": "resume", "note": "all fine now"}).status_code == 403
        assert client.post(f"/admin/orders/{b}/resolve", headers=admin, json={"outcome": "resume", "note": "Spec confirmed in writing"}).json()["status"] == "coo_in_progress"


def test_expired_quotations_cannot_be_accepted(test_db_engine):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.orm import sessionmaker

    from app.db.models import Quotation

    buyer = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    supplier = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"}
    with TestClient(app) as client:
        rfq = client.post("/rfqs", headers=buyer, json={"buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "Expiry test",
                                                         "quantity": 3, "target_unit_price_usd": 50, "destination_iso2": "GB"}).json()["id"]
        q = client.post("/quotes", headers=supplier, json={"rfq_id": rfq, "supplier_company_id": "comp_in_kovai_motors",
                                                            "quoted_unit_price_usd": 40, "valid_days": 7})
        assert q.status_code == 200, q.text
        qid = q.json()["id"]
        assert client.post("/quotes", headers=supplier, json={"rfq_id": rfq, "supplier_company_id": "comp_in_kovai_motors", "quoted_unit_price_usd": 40,
                                                              "valid_days": 0}).status_code == 422
        db = sessionmaker(bind=test_db_engine)()
        db.query(Quotation).filter(Quotation.id == qid).update({"valid_until": datetime.now(timezone.utc) - timedelta(days=1)})
        db.commit()
        db.close()
        late = client.post(f"/quotes/{qid}/accept", headers=buyer)
        assert late.status_code == 409 and "expired" in late.text


def test_in_app_notifications_reach_the_other_party_and_are_tenant_scoped():
    buyer = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    supplier = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"}
    other = {"X-Org-Id": "comp_us_heartland_mfg", "X-Role": "importer"}
    po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152",
          "destination_iso2": "GB", "quantity": 1, "agreed_unit_price_usd": 5}
    with TestClient(app) as client:
        before = client.get("/notifications", headers=supplier).json()["unread"]
        oid = client.post("/orders", headers=buyer, json=po).json()["id"]
        client.post(f"/orders/{oid}/cancel", headers=buyer, json={"reason": "Supplier lead time too long"})
        mine = client.get("/notifications", headers=supplier).json()
        assert mine["unread"] == before + 1 and mine["items"][0]["kind"] == "order_cancelled"
        assert "lead time" in mine["items"][0]["body"]
        assert all(i["kind"] != "order_cancelled" or oid in i["title"] for i in client.get("/notifications", headers=other).json()["items"])
        assert client.post("/notifications/read-all", headers=supplier).json()["marked"] >= 1
        assert client.get("/notifications", headers=supplier).json()["unread"] == 0


def test_capital_coordinate_supplement_is_well_formed():
    import json
    from pathlib import Path

    data = json.loads((Path(__file__).resolve().parent.parent / "app" / "data" / "capital_coordinates_supplement.json").read_text(encoding="utf-8"))["coordinates"]
    assert len(data) >= 30
    for iso2, (lat, lon) in data.items():
        assert len(iso2) == 2 and iso2.isupper() and -90 <= lat <= 90 and -180 <= lon <= 180
    assert data["TW"][0] > 24 and data["TW"][1] > 120  # Taipei sanity
    assert not {"AQ", "BV", "HM", "UM"} & set(data)  # no capital, intentionally absent


def test_kyb_expires_after_a_year_and_can_be_renewed(test_db_engine):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.orm import sessionmaker

    from app.db.models import Company

    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    with TestClient(app) as client:
        reg = client.post("/auth/register", json={"email": "exp@kyb.example", "password": "Str0ng!Passw0rd", "full_name": "Exp Owner",
                                                  "company_name": "Expiry Co", "country_iso2": "IN", "dpdp_consent": True}).json()
        org, h = reg["user"]["org_id"], {"Authorization": f"Bearer {reg['access_token']}"}
        pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
        client.post("/documents/upload", headers=h, data={"resource_type": "company", "resource_id": org, "doc_category": "kyb_registration"},
                    files={"file": ("reg.pdf", pdf, "application/pdf")})
        client.post(f"/companies/{org}/kyb/submit", headers=h)
        snap = client.post(f"/admin/kyb/{org}/decision", headers=admin, json={"approve": True, "note": ""}).json()
        assert snap["valid_until"] and snap["expired"] is False
        assert client.get("/auth/me", headers=h).json()["can_transact"] is True
        db = sessionmaker(bind=test_db_engine)()
        db.query(Company).filter(Company.id == org).update({"kyb_valid_until": datetime.now(timezone.utc) - timedelta(days=1)})
        db.commit()
        db.close()
        assert client.get("/auth/me", headers=h).json()["can_transact"] is False
        rfq = client.post("/rfqs", headers=h, json={"buyer_company_id": org, "hs_code": "850152", "title": "Late RFQ", "quantity": 5,
                                                    "target_unit_price_usd": 5, "destination_iso2": "GB"})
        assert rfq.status_code == 403 and "expired" in rfq.text
        assert client.post(f"/companies/{org}/kyb/submit", headers=h).json()["status"] == "kyb_submitted"  # renewal allowed


def test_llm_answers_with_invented_numbers_are_discarded():
    from app.services import llm

    facts = "Top market: United States, $2,055,534,541 imports, +6.4% YoY, 2.5% duty. Landed cost $14.86/unit."
    assert llm.ungrounded_numbers("The US imports about $2.06B, growing 6.4%, with a 2.5% duty.", facts) == []
    assert llm.ungrounded_numbers("Duty is 7.5% and imports are $9.9B.", facts) == [7.5, 9.9e9]
    assert llm.ungrounded_numbers("Consider the top 3 markets.", facts) == []  # tiny counts are not facts


def test_link_secret_is_independent_of_the_jwt_secret(monkeypatch):
    from app.core.config import settings
    from app.core.security import make_invite_token, read_invite_token

    monkeypatch.setattr(settings, "link_secret", "initial-link-secret-of-sufficient-length-1")
    tok = make_invite_token("comp_x", "a@b.example")
    assert read_invite_token(tok) == ("comp_x", "a@b.example")
    monkeypatch.setattr(settings, "jwt_secret", settings.jwt_secret + "-rotated")
    assert read_invite_token(tok)[0] == "comp_x"  # rotating the JWT secret leaves pending links valid
    monkeypatch.setattr(settings, "link_secret", "a-different-link-secret-of-sufficient-length")  # rotating the link secret does
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        read_invite_token(tok)


def test_landed_cost_warns_when_no_preferential_data_exists_for_the_destination():
    with TestClient(app) as client:
        r = client.post("/v1/landed-cost/calculate", json={"origin_country": "IN", "destination_country": "AE", "hs_code": "850152", "quantity": 100,
                                                          "unit_factory_cost_usd": 50, "unit_weight_kg": 5, "incoterm": "CIF"}).json()
        assert any("No preferential-tariff data on file for AE" in w for w in r["warnings"])


def test_kyb_snapshot_reports_whether_sanctions_screening_is_actually_active(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import SanctionsEntry

    admin = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "admin", "X-User-Id": "reviewer"}
    db = sessionmaker(bind=test_db_engine)()
    saved = [(e.source, e.source_uid, e.name, e.name_norm, e.programs) for e in db.query(SanctionsEntry).all()]
    db.query(SanctionsEntry).delete()
    db.commit()
    try:
        with TestClient(app) as client:
            snap = client.get("/companies/comp_in_kovai_motors/kyb", headers=admin).json()
            assert snap["screening_active"] is False
    finally:
        db.add_all(SanctionsEntry(source=a, source_uid=b, name=c, name_norm=d, programs=e) for a, b, c, d, e in saved)
        db.add(SanctionsEntry(source="OFAC_SDN", source_uid="9", name="X CORP", name_norm="x corp", programs="T"))
        db.commit()
        db.close()
    with TestClient(app) as client:
        assert client.get("/companies/comp_in_kovai_motors/kyb", headers=admin).json()["screening_active"] is True


def test_rate_limits_and_login_lockout_are_shared_across_workers_when_redis_is_available(monkeypatch):
    from starlette.requests import Request

    from app.core.security import InMemoryRateLimiter, LoginThrottle
    from app.services.cache_service import cache_service

    class FakeRedis:
        def __init__(self):
            self.d = {}

        def incr(self, k):
            self.d[k] = self.d.get(k, 0) + 1
            return self.d[k]

        def expire(self, k, ttl):
            pass

        def get(self, k):
            return self.d.get(k)

        def delete(self, k):
            self.d.pop(k, None)

    fake = FakeRedis()
    monkeypatch.setattr(cache_service, "_get_redis_client", lambda: fake)

    def req(path="/v1/countries"):
        return Request({"type": "http", "method": "GET", "path": path, "headers": [], "client": ("7.7.7.7", 1), "query_string": b""})

    worker_a, worker_b = InMemoryRateLimiter(max_per_minute=4, heavy_per_minute=100), InMemoryRateLimiter(max_per_minute=4, heavy_per_minute=100)
    assert [worker_a.check(req()), worker_b.check(req()), worker_a.check(req()), worker_b.check(req())] == [None] * 4
    assert worker_a.check(req()) is not None  # the 5th request is refused even though A alone has only seen 2

    t_a, t_b = LoginThrottle(max_failures=3), LoginThrottle(max_failures=3)
    r = req("/v1/auth/login")
    for t in (t_a, t_b, t_a):
        t.record_failure("x@y.example", r)
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        t_b.check("x@y.example", r)  # worker B sees failures recorded by A and B
    t_a.reset("x@y.example", r)
    t_b.check("x@y.example", r)  # cleared for everyone


def test_unavailable_redis_is_not_retried_on_every_call(monkeypatch):
    from app.services import cache_service as cs

    calls = []

    class Boom:
        @staticmethod
        def from_url(*a, **k):
            calls.append(1)
            raise ConnectionError("down")

    class FakeModule:
        Redis = Boom

    svc = cs.CacheService()
    monkeypatch.setattr(cs, "redis", FakeModule)
    assert [svc.incr_counter("k", 5) for _ in range(5)] == [None] * 5
    assert len(calls) == 1  # one attempt, then cached as unavailable


def test_manual_payment_ledger_buyer_declares_supplier_confirms_and_cancelled_orders_drop_out_of_totals(test_db_engine):
    buyer = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}
    supplier = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter"}
    po = {"buyer_company_id": "comp_gb_midlands_eng", "supplier_company_id": "comp_in_kovai_motors", "hs_code": "850152",
          "destination_iso2": "GB", "quantity": 10, "agreed_unit_price_usd": 100}  # $1,000
    with TestClient(app) as client:
        oid = client.post("/orders", headers=buyer, json=po).json()["id"]
        assert client.post(f"/orders/{oid}/payment/confirm", headers=supplier, json={"received_usd": 500}).status_code == 409  # nothing declared
        assert client.post(f"/orders/{oid}/payment/declare", headers=supplier, json={"amount_usd": 500, "reference": "TT-1"}).status_code == 403
        assert client.post(f"/orders/{oid}/payment/declare", headers=buyer, json={"amount_usd": 2000, "reference": "TT-1"}).status_code == 422  # > contract
        assert client.post(f"/orders/{oid}/payment/declare", headers=buyer, json={"amount_usd": 500, "reference": "TT-1"}).json()["payment_status"] == "declared"
        assert client.post(f"/orders/{oid}/payment/confirm", headers=buyer, json={"received_usd": 500}).status_code == 403  # buyer cannot self-confirm
        assert client.post(f"/orders/{oid}/payment/confirm", headers=supplier, json={"received_usd": 900}).status_code == 422
        assert client.post(f"/orders/{oid}/payment/confirm", headers=supplier, json={"received_usd": 500}).json()["payment_status"] == "part_paid"
        client.post(f"/orders/{oid}/payment/declare", headers=buyer, json={"amount_usd": 500, "reference": "TT-2"})
        assert client.post(f"/orders/{oid}/payment/confirm", headers=supplier, json={"received_usd": 1000}).json()["payment_status"] == "paid"
        assert client.post(f"/orders/{oid}/payment/declare", headers=buyer, json={"amount_usd": 1, "reference": "TT-3"}).status_code == 409

        before = sum(m["value"] for m in client.get("/orders", headers=buyer).json()["value_by_month"])
        extra = client.post("/orders", headers=buyer, json={**po, "quantity": 1000}).json()["id"]  # $100,000
        client.post(f"/orders/{extra}/cancel", headers=buyer, json={"reason": "Ordered by mistake"})
        listing = client.get("/orders", headers=buyer).json()
        row = next(i for i in listing["items"] if i["id"] == oid)
        assert row["payment_status"] == "paid" and row["payment_received_usd"] == 1000
        after = sum(m["value"] for m in listing["value_by_month"])
        assert after == before  # the cancelled $100k order is not counted


def test_government_tariff_parsers_read_uk_preference_measures_and_us_special_programmes():
    from app.services import gov_tariffs as g

    uk = {"included": [
        {"type": "duty_expression", "id": "a", "attributes": {"base": "6.00 %"}},
        {"type": "duty_expression", "id": "b", "attributes": {"base": "0.00 %"}},
        {"type": "duty_expression", "id": "c", "attributes": {"base": "3.00 % + 2.00 GBP / 100 kg"}},
        {"type": "measure", "id": "1", "relationships": {"measure_type": {"data": {"id": "103"}}, "duty_expression": {"data": {"id": "a"}}}},
        {"type": "measure", "id": "2", "relationships": {"measure_type": {"data": {"id": "142"}}, "duty_expression": {"data": {"id": "b"}}}},
        {"type": "measure", "id": "3", "relationships": {"measure_type": {"data": {"id": "142"}}, "duty_expression": {"data": {"id": "c"}}}},  # compound: ignored
    ]}
    assert g.parse_uk_commodity(uk) == (6.0, 0.0)

    lines = [{"htsno": "8501.52.40.00", "general": "3.7%", "special": "Free (A,AU,BH,CL,KR,S,SG)"},
             {"htsno": "8501.52.80", "general": "Free", "special": ""},
             {"htsno": "8501.52.80.20", "general": "", "special": ""},
             {"htsno": "8501.53.00", "general": "9%", "special": ""}]  # other HS6: ignored
    sg = g.parse_us(lines, "850152", "SG")
    assert (sg.tariff_type, sg.avg, sg.max) == ("PREF", 0.0, 0.0)
    india = g.parse_us(lines, "850152", "IN")  # no US programme names India
    assert (india.tariff_type, india.avg, india.max) == ("MFN", 1.85, 3.7)
    assert g.parse_us([{"htsno": "1.1", "general": "1.5¢/kg", "special": ""}], "850152", "IN") is None  # specific duties are not guessed
    assert g._pct("Free") == 0.0 and g._pct("3.70 %") == 3.7 and g._pct("5% + 2c/kg") is None


def test_lane_preference_prefers_official_uk_data_and_labels_its_source(test_db_engine, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.core.config import settings
    from app.services import gov_tariffs, landed_cost

    monkeypatch.setattr(settings, "enable_live_external_fetch", True)
    monkeypatch.setattr(gov_tariffs, "fetch", lambda imp, exp, hs: gov_tariffs.GovObs(2026, "PREF", 0.0, 0.0, 0.0, "UK_TRADE_TARIFF", 4))
    db = sessionmaker(bind=test_db_engine)()
    db.info["allow_live_lane_lookup"] = True
    try:
        row = landed_cost._lane_preference(db, "VN", "GB", "640399")
        assert (row.source_id, row.tariff_type, row.avg_pct) == ("UK_TRADE_TARIFF", "PREF", 0.0)
        assert landed_cost._lane_preference(db, "VN", "GB", "640399").id == row.id  # cached, not refetched
    finally:
        db.close()


def test_benchmark_freight_shows_a_quote_range_and_a_forwarder_quote_replaces_it(test_db_engine):
    base = {"origin_country": "IN", "destination_country": "GB", "hs_code": "850152", "quantity": 100, "unit_factory_cost_usd": 100,
            "unit_weight_kg": 10, "freight_mode": "SEA_LCL"}  # no seeded SEA_LCL lane, so the benchmark path runs
    with TestClient(app) as client:
        est = client.post("/v1/landed-cost/calculate", json=base).json()
        assert any("benchmark estimate" in w and "between $" in w for w in est["warnings"])
        quoted = client.post("/v1/landed-cost/calculate", json={**base, "international_freight_total_usd": 900}).json()
        assert not any("benchmark estimate" in w for w in quoted["warnings"])


def test_wits_reporter_codes_are_zero_padded():
    from app.services import wits

    assert wits.wits_code("AU", "36") == "036" and wits.wits_code("BR", "076") == "076" and wits.wits_code("AF", "4") == "004"
    assert wits.wits_code("IN", "356") == "356" and wits.wits_code("US", "842") == "840"
    assert wits.wits_code("CH", "757") == "756" and wits.wits_code("NO", "579") == "578"
    assert wits.wits_code("PA", "590") == "591" and wits.wits_code("RS", "688") == "891" and wits.wits_code("ET", "230") == "231" and wits.wits_code("KN", "658") == "659"


def test_eu_taric_rows_are_parsed_expanded_and_used_for_every_member_state(test_db_engine):
    from datetime import date

    from sqlalchemy.orm import sessionmaker

    from app.services import landed_cost
    from scripts.ingest_eu_taric import build, load, parse_pct

    def row(hs, kind, origin, duty, start="01-01-2020", end=""):
        return {"A": hs, "L": kind, "K": origin, "J": duty, "D": start, "E": end}

    rows = [row("8703230000", "103", "1011", "10.000 % "),
            row("8703230000", "142", "JP", "0.000 % "), row("8703230000", "142", "JP", "4.000 % "),  # lowest active wins
            row("8703230000", "142", "5500", "2.500 % "),  # Mercosur expands to its members
            row("8703230000", "142", "2020", "3.000 % "),  # GSP: applies to the listed members, minus exclusions
            row("8703230000", "142", "SG", "3.000 % + 2 EUR", ), row("8703230000", "142", "KR", "0.000 %", end="01-01-2021")]  # compound / expired
    by_lane, skipped = build(rows, date(2026, 12, 22), {("2020", "IN"): ["8703"]}, None, {"2020": {"IN", "ID"}})
    assert by_lane[("JP", "870323")] == [0.0] and by_lane[("BR", "870323")] == [2.5] and ("AR", "870323") in by_lane
    assert ("SG", "870323") not in by_lane and ("KR", "870323") not in by_lane
    assert ("IN", "870323") not in by_lane  # the Commission excludes cars from India's GSP
    assert by_lane[("ID", "870323")] == [3.0]  # Indonesia is a GSP member with no such exclusion
    assert skipped == {"compound_or_specific": 1, "group_not_modelled": 0} and parse_pct("6.5 %") == 6.5 and parse_pct("MIN 1 %") is None

    db = sessionmaker(bind=test_db_engine)()
    try:
        load(db, by_lane)
        for member in ("DE", "FR", "IT"):
            got = landed_cost._lane_preference(db, "JP", member, "870323")
            assert (got.source_id, got.avg_pct) == ("EU_TARIC", 0.0)
        assert landed_cost._lane_preference(db, "IN", "DE", "870323") is None or landed_cost._lane_preference(db, "IN", "DE", "870323").source_id != "EU_TARIC"
    finally:
        db.close()


def test_territories_inside_a_customs_area_use_the_parent_tariff_and_say_so():
    from app.services import landed_cost as lc

    assert lc.customs_area("pr") == "US" and lc.customs_area("GF") == "FR" and lc.customs_area("IM") == "GB" and lc.customs_area("DE") == "DE"
    assert all(v not in lc.CUSTOMS_AREA_OF for v in lc.CUSTOMS_AREA_OF.values())  # no chains


def _census_line(hs10, cty, **v):
    from scripts.ingest_us_freight import F

    line = list((hs10 + cty).ljust(688))
    for key, (a, b) in F.items():
        line[a:b] = str(v.get(key, 0)).rjust(15)
    return "".join(line)


def test_census_import_charges_become_observed_freight_per_kg_and_override_the_benchmark_for_us_lanes(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country, ObservedFreight
    from scripts.ingest_us_freight import aggregate, rows_from

    lines = [_census_line("8501520020", "5330", ves_val=900_000, ves_wgt=30_000, ves_cha=45_000, air_val=1000, air_wgt=50, air_cha=300),
             _census_line("8501520040", "5330", ves_val=100_000, ves_wgt=10_000, ves_cha=5_000),
             _census_line("8501520020", "9999", ves_val=500, ves_wgt=5, ves_cha=5)]  # unknown country code: dropped
    rows = list(rows_from(aggregate(lines, {"5330": "IN"}), 2025))
    sea = next(r for r in rows if r["mode"] == "SEA")
    assert sea["origin_iso2"] == "IN" and sea["hs_code"] == "850152" and sea["usd_per_kg"] == 1.25  # 50,000 charges / 40,000 kg
    assert sea["charges_pct_of_value"] == 5.0 and not any(r["mode"] == "AIR" for r in rows)  # 50 kg of air is too thin to trust

    db = sessionmaker(bind=test_db_engine)()
    db.add(ObservedFreight(origin_iso2="IN", hs_code="850152", mode="SEA", usd_per_kg=1.25, charges_pct_of_value=5.0, weight_kg=40000, value_usd=1_000_000, year=2025))
    db.add(Country(iso2="US", iso3="USA", m49_code="842", name="United States", flag_emoji="", region="North America", currency="USD", fx_to_usd=1.0, standard_vat_pct=0, applied_tariff_mean_pct=3.0, import_gdp_pct=15, ease_of_entry_score=90, last_updated="2026-12-18")) if not db.get(Country, "US") else None
    db.commit()
    db.close()
    base = {"origin_country": "IN", "destination_country": "US", "hs_code": "850152", "quantity": 100, "unit_factory_cost_usd": 100, "unit_weight_kg": 10}
    with TestClient(app) as client:
        res = client.post("/v1/landed-cost/calculate", json=base).json()
        assert any("observed 2025 average for US imports" in w and "$1.25/kg" in w for w in res["warnings"])
        assert not any("benchmark estimate" in w for w in res["warnings"])


def test_origin_distance_scaling_uses_the_measured_elasticity_not_proportionality(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country
    from app.services import landed_cost as lc
    from app.services.routes_service import haversine_km

    assert lc.DISTANCE_ELASTICITY == {"SEA": 0.25, "AIR": 0.33}
    db = sessionmaker(bind=test_db_engine)()
    try:
        for iso, lat, lon in (("IN", 28.6, 77.2), ("GB", 51.5, -0.1)):
            db.query(Country).filter(Country.iso2 == iso).update({"latitude": lat, "longitude": lon})
        db.add(Country(iso2="ZZ", iso3="ZZZ", m49_code="999", name="Farland", flag_emoji="", region="x", currency="USD", fx_to_usd=1.0, standard_vat_pct=0,
                       applied_tariff_mean_pct=0, import_gdp_pct=0, ease_of_entry_score=0, last_updated="", latitude=-40.0, longitude=170.0))
        db.commit()
        ratio = haversine_km(-40.0, 170.0, 51.5, -0.1) / haversine_km(28.6, 77.2, 51.5, -0.1)
        sea, air = lc._origin_distance_scale(db, "ZZ", "GB", "SEA"), lc._origin_distance_scale(db, "ZZ", "GB", "AIR")
        assert abs(sea - min(1.8, ratio ** 0.25)) < 1e-9 and abs(air - min(1.8, ratio ** 0.33)) < 1e-9
        assert 1.0 < sea < ratio and sea < air  # far less than proportional; air a little steeper
    finally:
        db.close()


def test_data_freshness_flags_missing_stale_and_fresh_datasets(test_db_engine):
    from datetime import date

    from sqlalchemy.orm import sessionmaker

    from app.db.models import DataSource
    from app.services.data_freshness import freshness, parse_as_of

    assert parse_as_of("2025") == date(2025, 12, 31) and parse_as_of("2026-12-22 06:12:32") == date(2026, 12, 22) and parse_as_of("n/a") is None
    db = sessionmaker(bind=test_db_engine)()
    try:
        db.merge(DataSource(id="SANCTIONS_LISTS", name="s", source_type="sanctions", license="x", retrieved_at="2026-11-01", status="official"))
        db.merge(DataSource(id="EU_TARIC", name="t", source_type="tariffs", license="x", retrieved_at="2026-12-20", status="official"))
        db.commit()
        by = {i["source_id"]: i for i in freshness(db, date(2026, 12, 22))}
        assert by["SANCTIONS_LISTS"]["status"] == "stale" and by["SANCTIONS_LISTS"]["age_days"] == 51
        assert by["EU_TARIC"]["status"] == "fresh" and by["US_CENSUS_IMPORT_CHARGES"]["status"] in ("missing", "fresh")
    finally:
        db.close()
    with TestClient(app) as client:
        body = client.get("/data-freshness").json()
        assert "SANCTIONS_LISTS" in {i["source_id"] for i in body["items"]} and body["stale"]


def test_uk_and_eu_sanctions_list_parsers_keep_entities_and_reject_entity_declarations():
    import pytest

    from scripts.ingest_sanctions_lists import eu_entries, uk_entries

    uk = b"""<Designations><Designation><UniqueID>RUS1</UniqueID><RegimeName>Russia</RegimeName><IndividualEntityShip>Entity</IndividualEntityShip>
    <Names><Name><Name6>SOVKOMBANK</Name6><NameType>Primary Name</NameType></Name><Name><Name6>Sovcom Bank</Name6><NameType>Alias</NameType></Name></Names></Designation>
    <Designation><UniqueID>P1</UniqueID><IndividualEntityShip>Individual</IndividualEntityShip><Names><Name><Name6>Some Person</Name6><NameType>Primary Name</NameType></Name></Names></Designation></Designations>"""
    got = uk_entries(uk)
    assert [(e["name"], e["alias"], e["programs"]) for e in got] == [("SOVKOMBANK", False, "Russia"), ("Sovcom Bank", True, "Russia")]

    eu = b"""<export xmlns="http://eu.europa.ec/fpi/fsd/export"><sanctionEntity euReferenceNumber="EU.1.1" logicalId="1"><regulation programme="UKR"/>
    <subjectType code="enterprise" classificationCode="E"/><nameAlias wholeName="Wagner Group"/><nameAlias wholeName="wagner group"/><nameAlias wholeName="Groupe Wagner"/></sanctionEntity>
    <sanctionEntity logicalId="2"><subjectType code="person" classificationCode="P"/><nameAlias wholeName="A Person"/></sanctionEntity></export>"""
    got = eu_entries(eu)
    assert [(e["name"], e["alias"], e["programs"]) for e in got] == [("Wagner Group", False, "UKR"), ("Groupe Wagner", True, "UKR")]  # person skipped, duplicate dropped

    with pytest.raises(SystemExit):
        uk_entries(b'<!DOCTYPE x [<!ENTITY a "b">]><Designations/>')


def test_us_destination_warns_that_additional_duties_are_not_included(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country

    db = sessionmaker(bind=test_db_engine)()
    if not db.get(Country, "US"):
        db.add(Country(iso2="US", iso3="USA", m49_code="842", name="United States", flag_emoji="", region="North America", currency="USD", fx_to_usd=1.0,
                       standard_vat_pct=0, applied_tariff_mean_pct=3.0, import_gdp_pct=15, ease_of_entry_score=90, last_updated="2026-12-18"))
        db.commit()
    db.close()
    base = {"origin_country": "IN", "destination_country": "US", "hs_code": "850152", "quantity": 10, "unit_factory_cost_usd": 100, "unit_weight_kg": 5}
    with TestClient(app) as client:
        warnings = client.post("/v1/landed-cost/calculate", json=base).json()["warnings"]
        assert any("Section 232 and 301" in w and "NOT included" in w for w in warnings)
        gb = client.post("/v1/landed-cost/calculate", json={**base, "destination_country": "GB"}).json()["warnings"]
        assert not any("Section 232" in w for w in gb)


def test_eu_gsp_gsp_plus_and_eba_use_the_listed_members_minus_per_country_exclusions():
    from datetime import date

    from scripts.ingest_eu_taric import build, expand, gsp_exclusions, gsp_members, prefix_of

    assert prefix_of("2700000000") == "27" and prefix_of("2519901000") == "25199010" and prefix_of("8501520000") == "850152"
    assert expand("2700000000", ["270900", "270111", "280100"]) == ["270900", "270111"] and expand("8501520000", None) == ["850152"]
    today = date(2026, 12, 22)

    comp = [{"A": "2020", "G": "IN", "I": "01-01-1984", "J": ""}, {"A": "2020", "G": "ID", "I": "01-01-1984", "J": ""},
            {"A": "2027", "G": "PK", "I": "01-01-2014", "J": ""}, {"A": "2005", "G": "BD", "I": "01-01-1997", "J": ""},
            {"A": "2005", "G": "OLD", "I": "01-01-1997", "J": "01-01-2020"},  # ended membership
            {"A": "1005", "G": "AD", "I": "01-01-2005", "J": ""}]  # not a GSP group
    members = gsp_members(comp, today)
    assert members == {"2020": {"IN", "ID"}, "2027": {"PK"}, "2005": {"BD"}}

    def ex(group, country, hs):
        return {"A": hs, "D": "01-01-2026", "E": "", "I": group, "J": "142", "K": country}

    excl = gsp_exclusions([ex("2020", "IN", "8501000000"), ex("2020", "IN", "2519901000"), ex("2027", "PK", "6109000000"),
                           {**ex("2020", "ID", "0306000000"), "J": "103"}], today)  # a non-142 exclusion is not ours
    assert excl == {("2020", "IN"): ["8501", "25199010"], ("2027", "PK"): ["6109"]}

    def row(hs, origin, duty):
        return {"A": hs, "L": "142", "K": origin, "J": duty, "D": "01-01-2026", "E": ""}

    rows = [row("0306170010", "2020", "3.600 % "), row("0306170090", "2020", "4.600 % "),  # two national lines, one HS6: range kept
            row("8501520000", "2020", "0.000 % "),  # excluded for India only
            row("2519901000", "2020", "0.000 % "),  # excluded for India (partly overlaps HS6 251990, so dropped whole)
            row("4202000000", "2020", "1.650 % "),  # heading-level row expands to the HS6 codes below it
            row("6109100010", "2027", "0.000 % "),  # GSP+ for Pakistan, but T-shirts are excluded for it
            row("6403990000", "2027", "0.000 % "), row("6403990000", "2005", "0.000 % ")]  # GSP+ and EBA members
    by_lane, _ = build(rows, today, excl, ["420222", "420231", "850152"], members)
    assert sorted(by_lane[("IN", "030617")]) == [3.6, 4.6] and sorted(by_lane[("ID", "030617")]) == [3.6, 4.6]
    assert by_lane[("IN", "420222")] == [1.65] and by_lane[("ID", "420222")] == [1.65]
    assert ("IN", "850152") not in by_lane and ("IN", "251990") not in by_lane and ("ID", "850152") in by_lane
    assert ("PK", "610910") not in by_lane and by_lane[("PK", "640399")] == [0.0] and by_lane[("BD", "640399")] == [0.0]
    assert ("BD", "610910") not in by_lane and ("PK", "030617") not in by_lane  # no cross-group leakage


def test_road_option_exists_only_between_countries_that_share_a_land_border():
    from scripts.build_country_borders import build
    from app.services.routes_service import land_borders

    src = [{"cca2": "IN", "cca3": "IND", "borders": ["PAK", "NPL"]}, {"cca2": "PK", "cca3": "PAK", "borders": ["IND"]},
           {"cca2": "NP", "cca3": "NPL", "borders": ["IND"]}, {"cca2": "LK", "cca3": "LKA", "borders": ["IND"]}]  # LK -> IN is one-sided
    assert build(src) == {"IN": ["NP", "PK"], "NP": ["IN"], "PK": ["IN"]}
    borders = land_borders()
    assert "PK" in borders["IN"] and "LK" not in borders["IN"] and "GB" not in borders["IN"] and "FR" in borders["DE"]
    assert all(a in borders[b] for a, ns in borders.items() for b in ns)  # symmetric


def test_road_option_for_a_neighbour_has_distance_and_transit_time(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country

    db = sessionmaker(bind=test_db_engine)()
    if not db.get(Country, "PK"):
        db.add(Country(iso2="PK", iso3="PAK", m49_code="586", name="Pakistan", flag_emoji="", region="South Asia", currency="PKR", fx_to_usd=0.0036, standard_vat_pct=18,
                       applied_tariff_mean_pct=10, import_gdp_pct=15, ease_of_entry_score=50, latitude=33.6844, longitude=73.0479, last_updated="2026-12-18"))
    db.query(Country).filter(Country.iso2 == "IN").update({"latitude": 28.6353, "longitude": 77.225})
    db.commit()
    db.close()
    with TestClient(app) as client:
        road = client.get("/v1/routes/options?origin=IN&destination=PK").json()["options"][-1]
        assert road["mode"] == "ROAD" and road["available"] is True and 500 < road["distance_km"] < 1000
        assert 1 <= road["transit_days"]["min"] < road["transit_days"]["max"] <= 6 and "share a land border" in road["notes"][0]


def test_uk_lookup_stops_at_its_time_budget_and_uses_the_lines_read_so_far(monkeypatch):
    from app.services import gov_tariffs as g

    calls = []
    heading = {"included": [{"type": "commodity", "attributes": {"goods_nomenclature_item_id": f"85015200{n:02d}", "leaf": True}} for n in range(6)]}
    doc = {"included": [{"type": "duty_expression", "id": "a", "attributes": {"base": "6.00 %"}},
                        {"type": "measure", "id": "1", "relationships": {"measure_type": {"data": {"id": "103"}}, "duty_expression": {"data": {"id": "a"}}}}]}

    clock = {"t": 0.0}
    monkeypatch.setattr(g.time, "monotonic", lambda: clock["t"])

    def fake_get(url, params=None):
        calls.append(url)
        clock["t"] += 5.0  # every call takes 5 s
        return heading if "/headings/" in url else doc

    monkeypatch.setattr(g, "_get", fake_get)
    got = g.fetch_uk("850152", "IN")
    assert got is not None and got.avg == 6.0 and 2 <= len(calls) <= 5  # heading + a few leaves, then it stopped (12 s budget), not all 6


def test_us_footnotes_that_cite_chapter_99_are_surfaced_not_priced():
    from app.services.gov_tariffs import parse_us

    lines = [{"htsno": "7306.30.50", "general": "Free", "special": "", "footnotes": [{"value": "See 9903.90.09. "}]},
             {"htsno": "7306.30.30.00", "general": "Free", "special": "", "footnotes": [{"value": "See 9903.88.03 and 9903.81.90."}, {"value": "Other note"}]},
             {"htsno": "7306.30.10.10", "general": "Free", "special": ""}]
    got = parse_us(lines, "730630", "CN")
    assert got.avg == 0.0 and got.notes == "9903.81.90, 9903.88.03, 9903.90.09"  # cited, sorted, and no rate added
    assert parse_us([{"htsno": "6109.10.00", "general": "16.5%", "special": ""}], "610910", "IN").notes is None


@pytest.mark.skipif(not os.environ.get("TRADEBRIDGE_TEST_REDIS_URL"), reason="needs a real Redis (set TRADEBRIDGE_TEST_REDIS_URL; CI provides one)")
def test_shared_counters_and_throttles_work_against_a_real_redis(monkeypatch):
    import time as _t
    import uuid

    from fastapi import HTTPException
    from starlette.requests import Request

    from app.core import security
    from app.core.config import settings
    from app.services.cache_service import cache_service

    monkeypatch.setattr(settings, "redis_url", os.environ["TRADEBRIDGE_TEST_REDIS_URL"])
    monkeypatch.setattr(cache_service, "_redis_checked_at", 0.0)
    assert cache_service._get_redis_client() is not None, "Redis not reachable"

    key = f"test:{uuid.uuid4()}"
    assert [cache_service.incr_counter(key, 60) for _ in range(3)] == [1, 2, 3] and cache_service.get_counter(key) == 3
    cache_service.delete_key(key)
    assert cache_service.get_counter(key) == 0
    short = f"test:{uuid.uuid4()}"
    cache_service.incr_counter(short, 1)
    _t.sleep(1.6)
    assert cache_service.get_counter(short) == 0  # the window expires on its own

    ip = f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.9"
    req = Request({"type": "http", "method": "GET", "path": "/v1/countries", "headers": [], "client": (ip, 1), "query_string": b""})
    a, b = security.InMemoryRateLimiter(max_per_minute=3, heavy_per_minute=100), security.InMemoryRateLimiter(max_per_minute=3, heavy_per_minute=100)
    assert [a.check(req), b.check(req), a.check(req)] == [None] * 3 and b.check(req) is not None  # two "workers", one shared budget

    login = Request({"type": "http", "method": "POST", "path": "/v1/auth/login", "headers": [], "client": (ip, 2), "query_string": b""})
    email = f"{uuid.uuid4()}@lock.example"
    t1, t2 = security.LoginThrottle(max_failures=2), security.LoginThrottle(max_failures=2)
    t1.record_failure(email, login)
    t2.record_failure(email, login)
    with pytest.raises(HTTPException):
        t1.check(email, login)
    t2.reset(email, login)
    t1.check(email, login)


def _xlsx_with_inline_strings(rows: list[list[str]]) -> bytes:
    """A minimal workbook shaped like the EU TARIC exports: one sheet, inline strings, no shared-strings table."""
    import io
    import zipfile

    def col(i):
        return "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i]

    body = "".join(
        f'<row r="{r}">' + "".join(f'<c r="{col(c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>' for c, v in enumerate(vals)) + "</row>"
        for r, vals in enumerate(rows, 1))
    sheet = f'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_loader_parsers_read_small_fixtures_in_each_sources_format(tmp_path):
    import io
    import zipfile

    from scripts import ingest_sanctions_lists as sl
    from scripts.ingest_eu_taric import iter_rows
    from scripts.ingest_us_freight import census_country_map
    from app.services import wits

    # TARIC xlsx: the header row is skipped, inline strings are read, empty cells become ""
    path = tmp_path / "duties.xlsx"
    path.write_bytes(_xlsx_with_inline_strings([["Goods", "x", "x", "Start"], ["0306170010", "", "", "01-01-2026"]]))
    assert list(iter_rows(path)) == [{"A": "0306170010", "B": "", "C": "", "D": "01-01-2026"}]

    # OFAC: entity rows (blank type) become names; person rows are ignored; aliases attach to entities only
    sdn = b'100,"ACME SHIPPING CO","-0-","IRAN","","","","","","","",""\n200,"DOE, JOHN","individual","SDGT","","","","","","","",""\n'
    alt = b'100,1,"aka","ACME MARINE","",\n200,2,"aka","JD","",\n'
    got = sl.ofac_entries(sdn, alt)
    assert [(e["name"], e["alias"]) for e in got] == [("ACME SHIPPING CO", False), ("ACME MARINE", True)]

    # UN: an ENTITY with an alias yields two names; a document declaring entities is refused
    un = b"<R><ENTITIES><ENTITY><DATAID>7</DATAID><FIRST_NAME>NORTH TRADING</FIRST_NAME><UN_LIST_TYPE>DPRK</UN_LIST_TYPE><ENTITY_ALIAS><ALIAS_NAME>N TRADING</ALIAS_NAME></ENTITY_ALIAS></ENTITY></ENTITIES></R>"
    assert [(e["name"], e["alias"]) for e in sl.un_entries(un)] == [("NORTH TRADING", False), ("N TRADING", True)]
    with pytest.raises(SystemExit):
        sl.un_entries(b'<!DOCTYPE r [<!ENTITY x "y">]><R/>')

    # WITS SDMX: the newest year wins per (product, partner, type); PRF is normalised to PREF
    G = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/generic}"
    def series(year, val, ttype):
        return (f'<g:Series xmlns:g="{G[1:-1]}"><g:SeriesKey><g:Value id="PRODUCTCODE" value="610910"/><g:Value id="PARTNER" value="356"/></g:SeriesKey>'
                f'<g:Obs><g:ObsDimension value="{year}"/><g:ObsValue value="{val}"/><g:Attributes><g:Value id="TARIFFTYPE" value="{ttype}"/>'
                f'<g:Value id="MIN_RATE" value="0"/><g:Value id="MAX_RATE" value="20"/><g:Value id="TOTALNOOFLINES" value="4"/></g:Attributes></g:Obs></g:Series>')
    xml = ("<g:DataSet xmlns:g=\"%s\">" % G[1:-1] + series(2021, 10, "MFN") + series(2022, 9, "MFN") + series(2020, 3, "PRF") + "</g:DataSet>").encode()
    obs = {(o.tariff_type, o.year, o.avg, o.min, o.max, o.lines) for o in wits.parse_series(xml)}
    assert obs == {("MFN", 2022, 9.0, 0.0, 20.0, 4), ("PREF", 2020, 3.0, 0.0, 20.0, 4)}

    # Census COUNTRY.txt: fixed-width code and name, matched to our names with the known spelling fixes
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("COUNTRY.txt", "5800       KOREA, SOUTH                                      \n5700       CHINA                                             \n9999       ATLANTIS                                          \n")
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
        assert census_country_map(zf, {"KR": "South Korea", "CN": "China"}) == {"5800": "KR", "5700": "CN"}

def test_wits_request_path_makes_one_short_attempt_and_loaders_keep_retrying(monkeypatch):
    import httpx

    from app.services import wits

    calls, sleeps = [], []
    monkeypatch.setattr(wits.httpx, "get", lambda url, timeout: (calls.append(timeout), (_ for _ in ()).throw(httpx.ConnectTimeout("slow")))[1])
    monkeypatch.setattr(wits.time, "sleep", lambda s: sleeps.append(s))
    with pytest.raises(RuntimeError):
        wits.fetch("840", "356", "610910", timeout=8.0, attempts=1)
    assert calls == [8.0] and sleeps == []  # a user request is never held by retries or sleeps
    calls.clear()
    with pytest.raises(RuntimeError):
        wits.fetch("840", "356", "610910")
    assert calls == [180.0] * 3 and sleeps == [3, 6]  # bulk loaders keep their patient defaults


def test_baci_country_codes_recover_namibia_and_taiwan_which_the_source_file_leaves_blank():
    from scripts.ingest_baci import map_country_codes

    ours = {"IN": "IND", "NA": "NAM", "TW": "TWN", "DE": "DEU"}
    rows = [{"country_code": "699", "country_iso2": "IN", "country_iso3": "IND"},
            {"country_code": "516", "country_iso2": "", "country_iso3": "NAM"},  # Namibia: blank ISO2 in CEPII's file
            {"country_code": "490", "country_iso2": "", "country_iso3": "S19"},  # "Other Asia, nes" = Taiwan in UN data
            {"country_code": "530", "country_iso2": "AN", "country_iso3": "ANT"},  # not in our table: ignored
            {"country_code": "999", "country_iso2": "", "country_iso3": "ZZZ"}]
    assert map_country_codes(rows, ours) == {"699": "IN", "516": "NA", "490": "TW"}


def test_country_reference_loader_replaces_placeholders_and_records_sources(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country
    from scripts.ingest_country_reference import apply, ease_from_lpi, parse_vat, parse_wb, pick_currency, region_for

    vat = parse_vat({"rates": [
        {"code": "AT", "standard_rate": 20, "source_name": "BMF", "official_source_url": "https://bmf.gv.at", "last_verified": "2026-11-05T00:00"},
        {"code": "BR", "standard_rate": None, "source_name": "Receita"},  # multi-tax country: no single rate, skipped
        {"code": "XX", "standard_rate": 99}, {"code": "YY", "standard_rate": True}]})  # absurd and non-numeric rows are skipped
    assert vat == {"AT": {"rate": 20.0, "source": "BMF", "url": "https://bmf.gv.at", "as_of": "2026-11-05"}}

    wb = [{"page": 1}, [{"countryiso3code": "AUT", "value": 3.1, "date": "2022"}, {"countryiso3code": "EUU", "value": 9.9, "date": "2022"},  # EUU: aggregate
                         {"countryiso3code": "NGA", "value": None, "date": "2023"}]]
    assert parse_wb(wb, {"AUT", "NGA"}) == {"AUT": (3.1, 2022)} and parse_wb([{"page": 1}, None], {"AUT"}) == {}
    assert ease_from_lpi(1) == 0 and ease_from_lpi(5) == 100 and ease_from_lpi(3.4) == 60.0
    assert pick_currency(["PAB", "USD"], {"PAB": 1.0}) == "PAB" and pick_currency(["XXX"], {"EUR": 0.9}) is None and pick_currency(["USD"], {}) == "USD"
    assert region_for({"subregion": "Eastern Asia"}) == "East Asia & Pacific" and region_for({"subregion": ""}) is None

    db = sessionmaker(bind=test_db_engine)()
    for iso2, iso3, name, region in (("AT", "AUT", "Austria", "Europe & Central Asia"), ("NG", "NGA", "Nigeria", "Sub-Saharan Africa"),
                                    ("TW", "TWN", "Taiwan, Province of China", "Global"), ("US", "USA", "United States", "North America")):
        if not db.get(Country, iso2):
            db.add(Country(iso2=iso2, iso3=iso3, m49_code="1", name=name, region=region, currency="USD", fx_to_usd=1.0, standard_vat_pct=15.0,
                           applied_tariff_mean_pct=6.0, import_gdp_pct=34.0, ease_of_entry_score=65.0, last_updated="2026-12-01"))
        else:
            db.query(Country).filter(Country.iso2 == iso2).update({"region": region, "standard_vat_pct": 15.0, "field_sources": None})
    db.commit()
    meta = {"AT": {"currencies": ["EUR"], "subregion": "Western Europe"}, "NG": {"currencies": ["NGN"], "subregion": "Western Africa"},
            "TW": {"currencies": ["TWD"], "subregion": "Eastern Asia"}, "US": {"currencies": ["USD"], "subregion": "Northern America"}}
    n = apply(db, vat=vat, tariff={"AUT": (3.1, 2022)}, imports={"AUT": (53.2, 2023)}, lpi={"AUT": (4.0, 2023)}, meta_by_iso2=meta,
              rates={"EUR": 0.9, "NGN": 1500.0, "TWD": 32.0}, today="2026-12-22")
    db.commit()
    at, ng, tw, us = (db.get(Country, k) for k in ("AT", "NG", "TW", "US"))
    assert (at.standard_vat_pct, at.applied_tariff_mean_pct, at.import_gdp_pct, at.ease_of_entry_score) == (20.0, 3.1, 53.2, 75.0)
    assert "MFN simple mean" in at.field_sources["applied_tariff_mean_pct"]["source"]  # the MFN mean, not the preference-netted "applied" one
    assert at.currency == "EUR" and round(at.fx_to_usd, 4) == round(1 / 0.9, 4) and at.field_sources["standard_vat_pct"]["source"] == "BMF"
    assert ng.currency == "NGN" and ng.standard_vat_pct == 15.0 and "standard_vat_pct" not in ng.field_sources  # no source: stays flagged as a placeholder
    assert tw.region == "East Asia & Pacific" and tw.currency == "TWD" and us.standard_vat_pct == 0.0 and "No federal VAT" in us.field_sources["standard_vat_pct"]["source"]
    assert n["vat"] == 2 and n["region"] == 1
    db.close()


def test_landed_cost_flags_an_unsourced_vat_rate_and_stops_when_it_is_sourced(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Country

    db = sessionmaker(bind=test_db_engine)()
    if not db.get(Country, "DE"):
        db.add(Country(iso2="DE", iso3="DEU", m49_code="276", name="Germany", flag_emoji="", region="Europe & Central Asia", currency="EUR", fx_to_usd=1.1,
                       standard_vat_pct=19, applied_tariff_mean_pct=5.1, import_gdp_pct=40, ease_of_entry_score=90, last_updated="2026-12-18"))
    db.query(Country).filter(Country.iso2 == "DE").update({"field_sources": None})
    db.commit()
    body = {"origin_country": "IN", "destination_country": "DE", "hs_code": "850152", "quantity": 10, "unit_factory_cost_usd": 100, "unit_weight_kg": 5}
    with TestClient(app) as client:
        w = client.post("/v1/landed-cost/calculate", json=body).json()["warnings"]
        assert any("No verified VAT/GST rate is on file for Germany" in x and "19%" in x for x in w)
        db.query(Country).filter(Country.iso2 == "DE").update({"field_sources": {"standard_vat_pct": {"source": "BMF", "url": "", "as_of": "2026-11-05"}}})
        db.commit()
        w = client.post("/v1/landed-cost/calculate", json=body).json()["warnings"]
        assert not any("No verified VAT/GST" in x for x in w)
        row = [c for c in client.get("/v1/countries?pageSize=300").json()["items"] if c["iso2"] == "DE"][0]
        assert row["field_sources"]["standard_vat_pct"]["source"] == "BMF"  # the API exposes provenance
    db.close()


def test_restriction_registry_matches_the_official_programme_lists():
    from app.services.restrictions import get_restriction, load_registry

    reg = load_registry()
    assert {c.iso2 for c in reg.countries if c.level == "embargo"} == {"KP", "IR", "CU"}  # comprehensive programmes only
    sy = get_restriction("SY")
    assert sy.level == "targeted" and "ended in July 2025" in sy.summary and sy.sources[0].endswith("syria-related-sanctions")  # US programme terminated 2025
    for iso in ("CF", "CD", "SS", "HT", "IQ", "LB", "ML", "NI", "SD", "LY", "SO", "YE", "RU", "BY", "MM", "VE", "AF"):
        assert get_restriction(iso) is not None, iso
    assert all(c.sources and c.regimes and c.summary for c in reg.countries) and reg.last_reviewed == "2026-12-22"


def test_landed_cost_warns_about_sanctioned_destinations_and_origins(test_db_engine):
    def warnings(client, origin, dest):
        r = client.post("/v1/landed-cost/calculate", json={"origin_country": origin, "destination_country": dest, "hs_code": "850152", "quantity": 10,
                        "unit_factory_cost_usd": 100, "unit_weight_kg": 5, "freight_mode": "SEA_FCL", "incoterm": "DDP"})
        assert r.status_code == 200, r.text
        return [w for w in r.json()["warnings"] if w.startswith("Sanctions:")]

    with TestClient(app) as client:
        kp = warnings(client, "IN", "KP")
        assert len(kp) == 1 and "destination (KP)" in kp[0] and "comprehensive embargo" in kp[0]
        ru = warnings(client, "RU", "DE")
        assert len(ru) == 1 and "origin (RU)" in ru[0] and "sectoral" in ru[0]
        assert warnings(client, "IN", "DE") == []


def test_ntm_loader_expands_the_eu_and_landed_cost_names_the_requirements(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import NtmProfile
    from scripts.ingest_ntm import build

    ind = [
        {"ReporterIS03": "EUN", "NTMCode": "A", "Sector": "Textiles and Clothing", "NTM Frequency ratio": "40.5", "NTM Coverage ratio": "50", "NTM affected product - count": "10"},
        {"ReporterIS03": "EUN", "NTMCode": "A110", "Sector": "Textiles and Clothing", "NTM Frequency ratio": "9", "NTM Coverage ratio": "9", "NTM affected product - count": "1"},
        {"ReporterIS03": "EUN", "NTMCode": "B", "Sector": "All sectors", "NTM Frequency ratio": "70", "NTM Coverage ratio": "70", "NTM affected product - count": "5"},
        {"ReporterIS03": "ZZZ", "NTMCode": "A", "Sector": "Animal", "NTM Frequency ratio": "5", "NTM Coverage ratio": "5", "NTM affected product - count": "1"},
    ]
    years = [{"CountryISO3": "EUN", "year": "2015", "TradeFlow": "Import"}, {"CountryISO3": "EUN", "year": "2012", "TradeFlow": "Import"}]
    rows = build(ind, years, {})
    assert len(rows) == 27 and {r["importer_iso2"] for r in rows} >= {"DE", "FR"} and rows[0]["data_year"] == 2015  # letters only, no all-sector rows, unknown reporters skipped

    db = sessionmaker(bind=test_db_engine)()
    db.query(NtmProfile).delete()
    db.add_all([NtmProfile(importer_iso2="DE", sector="Textiles and Clothing", ntm_code="A", frequency_pct=40.5, coverage_pct=50, affected_products=10, data_year=2015),
                NtmProfile(importer_iso2="DE", sector="Textiles and Clothing", ntm_code="B", frequency_pct=60.4, coverage_pct=3, affected_products=1, data_year=2015),
                NtmProfile(importer_iso2="DE", sector="Animal", ntm_code="A", frequency_pct=90, coverage_pct=3, affected_products=1, data_year=2015)])
    db.commit()
    with TestClient(app) as client:
        w = client.post("/v1/landed-cost/calculate", json={"origin_country": "IN", "destination_country": "DE", "hs_code": "610910", "quantity": 10,
                        "unit_factory_cost_usd": 100, "unit_weight_kg": 1}).json()["warnings"]
        ntm = [x for x in w if x.startswith("Non-tariff requirements")]
        assert len(ntm) == 1 and "technical standards" in ntm[0] and "60% of textiles and clothing" in ntm[0] and "2015" in ntm[0]
        assert "sanitary" not in ntm[0]  # SPS is not claimed for a non-biological sector, whatever the source says
        w = client.post("/v1/landed-cost/calculate", json={"origin_country": "IN", "destination_country": "DE", "hs_code": "020230", "quantity": 10,
                        "unit_factory_cost_usd": 100, "unit_weight_kg": 1}).json()["warnings"]
        assert any("sanitary/phytosanitary" in x and "90% of animal" in x for x in w)
        w = client.post("/v1/landed-cost/calculate", json={"origin_country": "IN", "destination_country": "DE", "hs_code": "850152", "quantity": 10,
                        "unit_factory_cost_usd": 100, "unit_weight_kg": 1}).json()["warnings"]
        assert not any(x.startswith("Non-tariff") for x in w)  # no profile for that sector -> no claim
    db.query(NtmProfile).delete()
    db.commit()
    db.close()


def test_trade_remedy_loader_keeps_only_measures_in_force_and_landed_cost_flags_them(test_db_engine):
    from datetime import date

    from sqlalchemy.orm import sessionmaker

    from app.db.models import TradeRemedy
    from scripts.ingest_trade_remedies import build

    def row(code, origin, mtype, duty, start="40000", end="", legal="Regulation 1/25"):
        return {"A": code, "D": start, "E": end, "I": legal, "J": duty, "K": origin, "L": mtype}

    rows = [
        row("8501520000", "CN", "552", "Cond:  A cert: D-008 (01):10.000 % ; A (01):35.600 % "),
        row("8501521000", "CN", "552", "Cond:  A (01):20.000 % "),
        row("8501520000", "CN", "552", "5.000 %", end="40100"),                     # expired
        row("8501520000", "CN", "552", "5.000 %", start="99999"),                   # not yet in force
        row("8501520000", "IN", "554", "Cond:  A (01):68.600 EUR TNE I "),
        row("8501520000", "1011", "695", "50.000 % "),                              # all-origin additional duty: not a remedy
        row("8501520000", "RU", "695", "35.000 % "),
        row("8501520000", "CN", "106", "0.000 % "),                                 # an ordinary measure
        row("9999990000", "CN", "552", "9.000 %"),                                  # HS6 not in our catalogue
    ]
    got = {(r["origin_iso2"], r["kind"]): r for r in build(rows, date(2026, 12, 22), {"850152"})}
    assert set(got) == {("CN", "ANTIDUMPING"), ("IN", "COUNTERVAIL"), ("RU", "ADDITIONAL")}
    cn = got[("CN", "ANTIDUMPING")]
    assert (cn["min_pct"], cn["max_pct"], cn["cn_codes"]) == (10.0, 35.6, 2) and got[("IN", "COUNTERVAIL")]["has_specific_duty"] and got[("IN", "COUNTERVAIL")]["min_pct"] is None

    db = sessionmaker(bind=test_db_engine)()
    db.query(TradeRemedy).delete()
    db.add(TradeRemedy(**cn))
    db.commit()
    body = {"destination_country": "DE", "hs_code": "850152", "quantity": 10, "unit_factory_cost_usd": 100, "unit_weight_kg": 5}
    with TestClient(app) as client:
        w = client.post("/v1/landed-cost/calculate", json={**body, "origin_country": "CN"}).json()["warnings"]
        hit = [x for x in w if x.startswith("EU anti-dumping duty")]
        assert len(hit) == 1 and "10% to 35.6%" in hit[0] and "NOT included" in hit[0] and "2 commodity code" in hit[0]
        assert not any("anti-dumping" in x for x in client.post("/v1/landed-cost/calculate", json={**body, "origin_country": "IN"}).json()["warnings"])
        assert not any("anti-dumping" in x for x in client.post("/v1/landed-cost/calculate", json={**body, "origin_country": "CN", "destination_country": "US"}).json()["warnings"])
    db.query(TradeRemedy).delete()
    db.commit()
    db.close()


def test_landed_cost_flags_a_small_consignment_for_low_value_relief(test_db_engine):
    body = {"origin_country": "IN", "destination_country": "GB", "hs_code": "610910", "unit_factory_cost_usd": 10, "unit_weight_kg": 0.2}
    with TestClient(app) as client:
        small = client.post("/v1/landed-cost/calculate", json={**body, "quantity": 5}).json()["warnings"]
        assert sum(x.startswith("Small consignment") for x in small) == 1
        big = client.post("/v1/landed-cost/calculate", json={**body, "quantity": 500}).json()["warnings"]
        assert not any(x.startswith("Small consignment") for x in big)


def test_uk_trade_remedy_scan_is_loaded_and_flagged_for_gb_only(test_db_engine):
    from datetime import date

    from sqlalchemy.orm import sessionmaker

    from app.db.models import TradeRemedy
    from scripts.ingest_trade_remedies import build_uk

    lines = [
        {"code": "0301919011", "type": "554", "area": "TR", "duty": "7.60 %", "start": "2021-01-01T00:00:00.000Z", "end": "2031-01-29T23:59:59.000Z"},
        {"code": "0301919019", "type": "554", "area": "TR", "duty": "1.50 %", "start": "2021-01-01T00:00:00.000Z", "end": None},
        {"code": "0301919011", "type": "554", "area": "TR", "duty": "9.00 %", "start": "2021-01-01T00:00:00.000Z", "end": "2022-01-01T00:00:00.000Z"},  # expired
        {"code": "0301919011", "type": "552", "area": "1011", "duty": "5.00 %", "start": "2021-01-01T00:00:00.000Z", "end": None},  # all origins: skipped
    ]
    rows = build_uk(lines, date(2026, 12, 22), {"030191"})
    assert len(rows) == 1 and (rows[0]["min_pct"], rows[0]["max_pct"], rows[0]["cn_codes"]) == (1.5, 7.6, 2) and rows[0]["importer_area"] == "GB"

    db = sessionmaker(bind=test_db_engine)()
    db.query(TradeRemedy).delete()
    db.add(TradeRemedy(**rows[0]))
    db.commit()
    body = {"origin_country": "TR", "hs_code": "030191", "quantity": 10, "unit_factory_cost_usd": 100, "unit_weight_kg": 5}
    with TestClient(app) as client:
        gb = client.post("/v1/landed-cost/calculate", json={**body, "destination_country": "GB"}).json()["warnings"]
        assert any(x.startswith("UK countervailing") and "1.5% to 7.6%" in x for x in gb)
        assert not any("countervailing" in x for x in client.post("/v1/landed-cost/calculate", json={**body, "destination_country": "DE"}).json()["warnings"])
    db.query(TradeRemedy).delete()
    db.commit()
    db.close()


def test_registering_a_company_never_verifies_it(test_db_engine):
    with TestClient(app) as client:
        r = client.post("/v1/companies", headers={"X-Org-Id": "someone", "X-Role": "exporter"},
                        json={"name": "Typed A Number Ltd", "country_iso2": "IN", "iec_or_reg_id": "x", "gstin_or_tax_id": "y"})
        assert r.status_code == 200 and r.json()["verification_status"] == "pending_kyb"


@pytest.mark.parametrize("change", [
    {"verification_status": "kyb_revoked"}, {"sanctions_status": "review"}, {"kyb_valid_until": datetime(2020, 1, 1, tzinfo=timezone.utc)}])
def test_a_supplier_blocked_after_quoting_cannot_be_awarded_the_order(test_db_engine, change):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import Company, RFQ

    buyer, supplier = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}, {"X-Org-Id": "comp_de_rhein_ind", "X-Role": "exporter"}
    db = sessionmaker(bind=test_db_engine)()
    company = db.get(Company, "comp_de_rhein_ind")
    before = {k: getattr(company, k) for k in ("verification_status", "sanctions_status", "kyb_valid_until", "data_provenance")}
    company.data_provenance = db.get(Company, "comp_gb_midlands_eng").data_provenance
    db.commit()
    try:
        with TestClient(app) as client:
            rfq = client.post("/v1/rfqs", headers=buyer, json={"buyer_company_id": "comp_gb_midlands_eng", "hs_code": "850152", "title": "Motors",
                                                               "destination_iso2": "GB", "quantity": 5, "target_unit_price_usd": 100}).json()["id"]
            quote = client.post("/v1/quotes", headers=supplier, json={"rfq_id": rfq, "supplier_company_id": "comp_de_rhein_ind",
                                                                      "quoted_unit_price_usd": 100, "lead_time_days": 10}).json()["id"]
            for k, v in change.items():
                setattr(company, k, v)
            db.commit()
            assert client.post(f"/v1/quotes/{quote}/accept", headers=buyer, json={}).status_code == 422
            db.expire_all()
            assert db.get(RFQ, rfq).status == "open"  # nothing was awarded
            for k in change:
                setattr(company, k, before[k])
            db.commit()
            assert client.post(f"/v1/quotes/{quote}/accept", headers=buyer, json={}).status_code == 200
    finally:
        for k, v in before.items():
            setattr(company, k, v)
        db.commit()
        db.close()


def test_a_busy_organization_does_not_push_others_out_of_their_own_lists(test_db_engine):
    from datetime import timedelta

    from sqlalchemy.orm import sessionmaker

    from app.db.models import AuditLog, DocumentVault, IntegrationSetting, WebhookDelivery

    now = datetime.now(timezone.utc)

    def rows(org, i, when):
        return [
            DocumentVault(id=f"busy_d_{org}{i}", tenant_id=org, resource_type="general", resource_id="r", doc_category="x", filename="a.pdf",
                          content_type="application/pdf", size_bytes=1, sha256_hex="0", storage_backend="local", storage_key="k",
                          uploaded_by_user_id="u", created_at=when),
            AuditLog(id=f"busy_a_{org}{i}", actor_user_id="u", actor_org_id=org, actor_role="exporter", action="X", resource_type="x",
                     resource_id="x", details={}, created_at=when),
            WebhookDelivery(id=f"busy_w_{org}{i}", integration_id=f"busy_i_{org}", tenant_id=org, event_type="x", target_url="", payload_json={},
                            signature_header="", delivery_status="dry_run", http_status=0, response_snippet="", created_at=when)]

    db = sessionmaker(bind=test_db_engine)()
    try:
        for org in ("busy_quiet", "busy_loud"):
            db.add(IntegrationSetting(id=f"busy_i_{org}", tenant_id=org, kind="webhook", name="n", target="", schedule_cron="", secret_prefix="",
                                      enabled=True, config_json={}))
        db.commit()
        db.add_all(rows("busy_quiet", 0, now - timedelta(days=1)))
        for i in range(210):
            db.add_all(rows("busy_loud", i, now + timedelta(days=1)))
        db.commit()
        with TestClient(app) as client:
            for path, expected in (("/v1/documents", "busy_d_busy_quiet0"), ("/v1/audit-logs", "busy_a_busy_quiet0"),
                                   ("/v1/integrations/deliveries", "busy_w_busy_quiet0")):
                got = client.get(path, headers={"X-Org-Id": "busy_quiet", "X-Role": "exporter"}).json()
                assert [r["id"] for r in got] == [expected], path
    finally:
        for model in (DocumentVault, AuditLog, WebhookDelivery, IntegrationSetting):
            db.query(model).filter(model.id.like("busy_%")).delete(synchronize_session=False)
        db.commit()
        db.close()


@pytest.mark.parametrize("dest,basis", [("US", "FOB"), ("CA", "FOB"), ("AU", "FOB"), ("NZ", "FOB"), ("ZA", "FOB"), ("DE", "CIF"), ("GB", "CIF")])
def test_duty_is_charged_on_each_importers_own_customs_value(test_db_engine, monkeypatch, dest, basis):
    from app.services import landed_cost

    real = landed_cost.resolve_effective_tariff_with_meta
    monkeypatch.setattr(landed_cost, "resolve_effective_tariff_with_meta", lambda *a: (10.0, 10.0, *real(*a)[2:]))
    with TestClient(app) as client:
        items = client.post("/v1/landed-cost", json={"origin_country": "IN", "destination_country": dest, "hs_code": "850152", "quantity": 100,
                                                     "unit_factory_cost_usd": 100, "unit_weight_kg": 10}).json()["line_items"]
    names = [li["component"] for li in items]
    duty = next(i for i, n in enumerate(names) if "Customs Duty" in n)
    fob = sum(li["total_usd"] for li in items[:4])  # goods, packaging, inland freight, export documents
    cif = fob + sum(li["total_usd"] for li in items[4:6])  # plus international freight and insurance
    assert cif > fob and duty == 6
    assert items[duty]["total_usd"] == pytest.approx((fob if basis == "FOB" else cif) * 0.10, abs=0.02)
    assert items[duty]["method"].endswith(basis)


def _landed(client, dest, **extra):
    return client.post("/v1/landed-cost", json={"origin_country": "IN", "destination_country": dest, "hs_code": "850152", "quantity": 100,
                                                "unit_factory_cost_usd": 100, "unit_weight_kg": 10} | extra).json()


def test_company_directory_hides_private_details_from_everyone_else(test_db_engine, monkeypatch):
    from app.core.config import settings

    private = ("registry_refs", "purchasing_contact", "sanctions_status", "risk_score")
    with TestClient(app) as client:
        for headers, visible in (({"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer"}, {"comp_gb_midlands_eng"}),
                                 ({"X-Org-Id": "platform_admin", "X-Role": "admin"}, None)):
            for c in client.get("/v1/companies", headers=headers).json():
                assert (c["risk_score"] is not None) == (visible is None or c["id"] in visible)
        monkeypatch.setattr(settings, "auth_mode", "jwt_strict")
        monkeypatch.setattr(settings, "jwt_secret", "k" * 40)
        for headers in ({}, {"Authorization": "Bearer broken"}):  # signed out, or an unusable token
            rows = client.get("/v1/companies", headers=headers).json()
            assert rows and all(c[k] is None for c in rows for k in private)


def test_cbam_is_charged_in_every_eu_country_and_nowhere_else(test_db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db.models import HSCode
    from app.services.wits import EU27

    db = sessionmaker(bind=test_db_engine)()
    code = db.query(HSCode.code).filter(HSCode.cbam_covered.is_(True)).first()[0]
    db.close()
    assert len(EU27) == 27
    with TestClient(app) as client:
        for dest in sorted(EU27):
            r = _landed(client, dest, hs_code=code)
            assert r["cbam_total_usd"] > 0 and any("50 tonnes" in w for w in r["warnings"]), dest
        assert _landed(client, "US", hs_code=code)["cbam_total_usd"] == 0


def test_every_quote_equals_its_own_included_lines(test_db_engine):
    with TestClient(app) as client:
        totals = {}
        for term in ("EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"):
            r = _landed(client, "GB", incoterm=term)
            included = sum(li["total_usd"] for li in r["line_items"] if li["included_in_incoterm_quote"])
            assert r["quoted_price_total_usd"] == pytest.approx(included, abs=0.02), term
            totals[term] = r["quoted_price_total_usd"]
        assert totals["EXW"] < totals["FCA"] < totals["FOB"]


@pytest.mark.parametrize("dest,origin,uplift,with_freight", [("CA", "IN", 1.0, False), ("ZA", "IN", 1.1, False), ("ZA", "NA", 1.0, False), ("AU", "IN", 1.0, True)])
def test_import_tax_uses_each_countrys_own_base(test_db_engine, dest, origin, uplift, with_freight):
    with TestClient(app) as client:
        r = _landed(client, dest, origin_country=origin)
    li = r["line_items"]
    base = sum(x["total_usd"] for x in li[:6 if with_freight else 4]) * uplift + li[6]["total_usd"]
    assert r["recoverable_vat"]["rate_pct"] > 0
    assert r["recoverable_vat_total_usd"] == pytest.approx(base * r["recoverable_vat"]["rate_pct"] / 100, abs=0.05)


def test_a_supplier_cannot_verify_its_own_documents(test_db_engine):
    body = {"document_name": "packing_list", "status": "verified"}
    with TestClient(app) as client:
        def mark(org, role):
            return client.post("/v1/orders/po_1/documents", headers={"X-Org-Id": org, "X-Role": role}, json=body).status_code

        orders = client.get("/v1/orders", headers={"X-Org-Id": "platform_admin", "X-Role": "admin"}).json()["items"]
        order = next(o for o in orders if o["id"] == "po_1")
        assert mark(order["supplier_company_id"], "exporter") == 403
        assert mark(order["buyer_company_id"], "importer") == 200


def test_webhooks_cannot_reach_shared_or_private_addresses():
    from app.services.webhook_service import validate_webhook_target_url as check

    for host in ("100.100.100.200", "100.64.0.1", "10.0.0.5", "169.254.169.254", "[::ffff:127.0.0.1]", "[fd00::1]"):
        assert check(f"http://{host}/hook")[0] is False, host
    assert check("https://8.8.8.8/hook")[0] is True


def test_starting_the_app_first_does_not_break_later_migrations(tmp_path):
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, inspect, text

    from app.main import prepare_schema

    head = ScriptDirectory("alembic").get_current_head()

    def version(engine):
        with engine.connect() as c:
            return MigrationContext.configure(c).get_current_revision()

    fresh = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    prepare_schema(fresh)
    assert version(fresh) == head and inspect(fresh).has_table("companies")
    migrated = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with migrated.begin() as c:
        c.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
        c.execute(text("INSERT INTO alembic_version VALUES ('c1e3a5b7d668')"))
    prepare_schema(migrated)
    assert not inspect(migrated).has_table("companies")  # left to `alembic upgrade`
    legacy = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with legacy.begin() as c:
        c.execute(text("CREATE TABLE companies (id VARCHAR PRIMARY KEY)"))
    prepare_schema(legacy)
    assert version(legacy) is None  # its real version is unknown, so it is not guessed
    for engine in (fresh, migrated, legacy):
        engine.dispose()
