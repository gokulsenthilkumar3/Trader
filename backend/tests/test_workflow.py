"""Messaging, shipments, documents, API keys, digests, webhooks, billing and the calculation tools."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import (Company, Country, IntegrationSetting, MonthlyImport, Notification, OrganizationUser, OrgSubscription, TariffQuota, TradeOrder,
                           WebhookDelivery)
from app.main import app

SELLER = {"X-Org-Id": "comp_in_kovai_motors", "X-Role": "exporter", "X-User-Id": "usr_s"}
BUYER = {"X-Org-Id": "comp_gb_midlands_eng", "X-Role": "importer", "X-User-Id": "usr_b"}


@pytest.fixture
def client(test_db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def Session(test_db_engine):
    return sessionmaker(bind=test_db_engine, autoflush=False)


@pytest.fixture
def order_id(Session):
    oid = f"po_wf_{uuid.uuid4().hex[:6]}"
    with Session() as db:
        db.add(TradeOrder(id=oid, tenant_id=BUYER["X-Org-Id"], buyer_company_id=BUYER["X-Org-Id"], supplier_company_id=SELLER["X-Org-Id"], hs_code="850152",
                          destination_iso2="GB", quantity=100, agreed_unit_price_usd=50, total_contract_value_usd=5000, documents_checklist={}))
        db.commit()
    return oid


@pytest.fixture
def outsider(Session):
    cid = f"comp_out_{uuid.uuid4().hex[:6]}"
    with Session() as db:
        like = db.get(Company, SELLER["X-Org-Id"])
        db.add(Company(id=cid, tenant_id=cid, name="Outsider Ltd", country_iso2="IN", role="exporter", verification_status="verified_kyb",
                       data_provenance=like.data_provenance))
        db.commit()
    return {"X-Org-Id": cid, "X-Role": "exporter", "X-User-Id": "usr_o"}


# ---- cron


def test_cron_matches_standard_semantics():
    from app.services.cron import next_run, parse, shortest_gap

    t = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)  # a Thursday
    assert next_run("0 9 * * 1", t) == datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)
    assert next_run("0 9 * * *", t) == t + timedelta(days=1)  # strictly after
    assert next_run("*/20 * * * *", t) == t + timedelta(minutes=20)
    assert next_run("0 0 29 2 *", t) == datetime(2028, 2, 29, tzinfo=timezone.utc)
    assert next_run("0 8 1 * 5", t) == datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)  # day-of-month OR weekday
    assert next_run("0 9 * * 7", t) == next_run("0 9 * * 0", t)
    assert next_run("30 6 1-7/2,20 1 *", t).day == 1
    assert shortest_gap("0,5 9 * * *", t) == timedelta(minutes=5)
    for bad in ("", "0 9 * *", "60 9 * * *", "0 9 * * 8", "a 9 * * *", "5-1 9 * * *", "*/0 * * * *"):
        with pytest.raises(ValueError):
            parse(bad)
    with pytest.raises(ValueError):
        next_run("0 0 30 2 *", t)


# ---- messages


def test_messages_stay_between_the_two_companies_and_track_unread(client, Session, order_id, outsider):
    r = client.post("/v1/messages/threads", headers=BUYER, json={"context_type": "order", "context_id": order_id, "body": "When does it ship?"})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    client.post(f"/v1/messages/threads/{tid}", headers=BUYER, json={"body": "Any news?"})
    with Session() as db:  # two messages, one notice
        assert db.query(Notification).filter(Notification.kind == "message_received", Notification.link.contains(tid)).count() == 1
    inbox = next(t for t in client.get("/v1/messages/threads", headers=SELLER).json() if t["id"] == tid)
    assert inbox["unread"] == 2 and inbox["last_message"] == "Any news?"
    seen = client.get(f"/v1/messages/threads/{tid}", headers=SELLER).json()["messages"]
    assert [m["mine"] for m in seen] == [False, False]
    assert next(t for t in client.get("/v1/messages/threads", headers=SELLER).json() if t["id"] == tid)["unread"] == 0
    client.post(f"/v1/messages/threads/{tid}", headers=SELLER, json={"body": "Friday"})
    assert next(t for t in client.get("/v1/messages/threads", headers=BUYER).json() if t["id"] == tid)["unread"] == 1

    admin = {"X-Org-Id": "platform", "X-Role": "admin"}
    for stranger in (outsider, admin):
        assert client.get(f"/v1/messages/threads/{tid}", headers=stranger).status_code == 404
        assert client.post(f"/v1/messages/threads/{tid}", headers=stranger, json={"body": "hi"}).status_code == 404
        assert client.get("/v1/messages/threads", headers=stranger).json() == []
    assert client.post("/v1/messages/threads", headers=outsider, json={"context_type": "order", "context_id": order_id, "body": "x"}).status_code == 404
    assert client.post(f"/v1/messages/threads/{tid}", headers=BUYER, json={"body": "   "}).status_code == 422


def test_rfq_messages_need_a_quoting_supplier_and_verified_sender(client, Session, outsider):
    rfq = client.post("/v1/rfqs", headers=BUYER, json={"buyer_company_id": BUYER["X-Org-Id"], "hs_code": "850152", "title": "Motors for messaging",
                                                      "destination_iso2": "GB", "quantity": 10, "target_unit_price_usd": 50}).json()["id"]
    body = {"context_type": "rfq", "context_id": rfq, "body": "Hello"}
    assert client.post("/v1/messages/threads", headers=BUYER, json=body | {"supplier_company_id": outsider["X-Org-Id"]}).status_code == 422  # cold contact
    first = client.post("/v1/messages/threads", headers=outsider, json=body)
    assert first.status_code == 200
    assert client.post("/v1/messages/threads", headers=outsider, json=body).json()["id"] == first.json()["id"]  # same conversation
    with Session() as db:
        db.get(Company, outsider["X-Org-Id"]).verification_status = "pending_kyb"
        db.commit()
    assert client.post("/v1/messages/threads", headers=outsider, json=body).status_code == 403


def test_message_rate_limit(client, order_id, outsider, monkeypatch):
    from app.api.v1 import workflow

    monkeypatch.setattr(workflow, "MESSAGES_PER_MINUTE", 0)
    assert client.post("/v1/messages/threads", headers=BUYER, json={"context_type": "order", "context_id": order_id, "body": "x"}).status_code == 429


# ---- shipments and documents


def test_shipment_updates_are_supplier_only_and_reach_the_buyer(client, Session, order_id, outsider):
    url = f"/v1/orders/{order_id}/shipment"
    details = {"carrier": "Maersk Line", "tracking_number": "MSKU 1/2", "mode": "SEA", "eta": "2027-01-20"}
    event = {"status": "departed", "occurred_on": date.today().isoformat(), "location": "Chennai"}
    assert client.get(url, headers=BUYER).json()["shipment"] is None
    assert client.post(url + "/events", headers=SELLER, json=event).status_code == 409  # carrier first
    assert client.put(url, headers=BUYER, json=details).status_code == 403
    assert client.put(url, headers=outsider, json=details).status_code == 403
    assert client.get(url, headers=outsider).status_code == 403
    assert client.put(url, headers=SELLER, json=details | {"eta": "20/01/2027"}).status_code == 422
    saved = client.put(url, headers=SELLER, json=details).json()
    assert saved["shipment"]["tracking_url"].endswith("MSKU%201%2F2")
    assert client.post(url + "/events", headers=SELLER, json=event | {"occurred_on": "2099-01-01"}).status_code == 422
    assert client.post(url + "/events", headers=SELLER, json=event | {"status": "teleported"}).status_code == 422
    assert client.post(url + "/events", headers=SELLER, json=event).status_code == 200
    assert client.get(url, headers=BUYER).json()["events"][0]["location"] == "Chennai"
    with Session() as db:
        assert db.query(Notification).filter(Notification.org_id == BUYER["X-Org-Id"], Notification.kind == "shipment_updated", Notification.title.contains(order_id)).count() == 2


def test_generated_documents_use_order_data_and_land_in_the_vault(client, order_id):
    url = f"/v1/orders/{order_id}/documents/generate"
    assert client.post(url, headers=BUYER, json={"kind": "commercial_invoice"}).status_code == 403
    assert client.post(url, headers=SELLER, json={"kind": "packing_list"}).status_code == 422
    assert client.post(url, headers=SELLER, json={"kind": "packing_list", "net_weight_kg": 10, "gross_weight_kg": 5, "packages": 1}).status_code == 422
    doc = client.post(url, headers=SELLER, json={"kind": "commercial_invoice"}).json()
    listed = next(d for d in client.get(f"/v1/documents?resource_id={order_id}", headers=BUYER).json() if d["id"] == doc["id"])
    pdf = client.get("/v1" + listed["signed_download_path"])
    assert pdf.content.startswith(b"%PDF") and order_id.encode() in pdf.content and b"5,000.00" in pdf.content


def test_other_tenants_files_do_not_crowd_out_the_list(client, Session, order_id):
    from app.db.models import DocumentVault

    doc = client.post(f"/v1/orders/{order_id}/documents/generate", headers=SELLER, json={"kind": "commercial_invoice"}).json()["id"]
    with Session() as db:
        later = datetime.now(timezone.utc) + timedelta(hours=1)
        db.add_all([DocumentVault(id=f"doc_{uuid.uuid4().hex[:12]}", tenant_id="other", resource_type="company", resource_id="other", filename="x.pdf", size_bytes=1,
                                  sha256_hex="0", storage_key="x", created_at=later) for _ in range(210)])
        db.commit()
    try:
        assert doc in [d["id"] for d in client.get("/v1/documents", headers=SELLER).json()]
    finally:
        with Session() as db:
            db.query(DocumentVault).filter(DocumentVault.tenant_id == "other").delete()
            db.commit()


def test_s3_documents_are_written_and_read_through_the_client(monkeypatch):
    import io

    from app.services import storage_service as st

    class Fake:
        store: dict = {}

        class exceptions:
            class NoSuchKey(Exception):
                pass

        def put_object(self, Bucket, Key, Body):
            self.store[(Bucket, Key)] = Body

        def get_object(self, Bucket, Key):
            if (Bucket, Key) not in self.store:
                raise self.exceptions.NoSuchKey()
            return {"Body": io.BytesIO(self.store[(Bucket, Key)])}

    fake = Fake()
    monkeypatch.setattr(st, "_s3_client", lambda: fake)
    monkeypatch.setattr(settings, "document_storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "vault")
    backend, key = st.save_document_bytes("../evil", "doc_1", "a.pdf", b"data")
    assert backend == "s3" and ".." not in key
    monkeypatch.setattr(settings, "document_storage_backend", "local")  # switching back must not lose S3 files
    assert st.read_document_bytes(key, "s3") == b"data"
    with pytest.raises(Exception) as e:
        st.read_document_bytes("nope", "s3")
    assert e.value.status_code == 404
    monkeypatch.setattr(settings, "document_storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "")
    with pytest.raises(RuntimeError):
        settings.assert_auth_config_safe()


# ---- API keys, feeds, digests, webhooks


def test_api_keys_are_read_only_scoped_and_revocable(client, order_id, monkeypatch):
    made = client.post("/v1/integrations", headers=SELLER, json={"kind": "api_key", "name": "ERP"}).json()
    assert made["secret_once"] not in json.dumps(client.get("/v1/integrations", headers=SELLER).json())
    monkeypatch.setattr(settings, "auth_mode", "jwt_strict")
    key = {"Authorization": f"Bearer {made['secret_once']}"}
    got = client.get("/v1/orders?pageSize=100", headers=key)
    assert got.status_code == 200 and all(SELLER["X-Org-Id"] in (o["buyer_company_id"], o["supplier_company_id"]) for o in got.json()["items"])
    assert client.get("/v1/orders", headers=key | {"X-Org-Id": BUYER["X-Org-Id"], "X-Role": "admin"}).json()["total"] == got.json()["total"]
    for method, path in (("GET", "/v1/integrations"), ("GET", "/v1/team"), ("GET", "/v1/audit-logs"), ("GET", "/v1/admin/kyb/queue"), ("GET", "/v1/billing"),
                         ("POST", "/v1/alerts/evaluate"), ("POST", f"/v1/orders/{order_id}/cancel"), ("GET", "/integrations")):
        r = client.request(method, path, headers=key, json={"reason": "long enough"} if method == "POST" else None)
        assert r.status_code == 403, (method, path, r.status_code)
    assert client.get("/v1/orders", headers={"Authorization": "Bearer tb_live_" + "0" * 32}).status_code == 401
    monkeypatch.setattr(settings, "auth_mode", "demo_headers")
    client.delete(f"/v1/integrations/{made['id']}", headers=SELLER)
    assert client.get("/v1/orders", headers=key).status_code == 401


def test_feeds_need_their_own_token(client):
    feed = client.post("/v1/integrations", headers=SELLER, json={"kind": "outlook", "name": "Cal", "target": "a@b.co", "schedule_cron": "0 9 * * 1"}).json()
    token = feed["config_json"]["feed_token"]
    ics = client.get(f"/v1/integrations/feeds/outlook/{token}.ics").text
    assert ics.count("BEGIN:VEVENT") == 20 and "T090000Z" in ics
    assert client.get("/v1/integrations/feeds/outlook/guess.ics").status_code == 404
    assert client.get(f"/v1/integrations/feeds/sheets/{token}.csv").status_code == 404  # wrong kind
    client.delete(f"/v1/integrations/{feed['id']}", headers=SELLER)
    assert client.get(f"/v1/integrations/feeds/outlook/{token}.ics").status_code == 404


def test_digests_go_only_to_the_team_and_send_once_per_run(client, Session, monkeypatch):
    from app.services import scheduled_reports as sr

    sent = []
    monkeypatch.setattr(sr, "send_email", lambda to, subject, body, attachments=None: sent.append((to, subject, body, attachments)) or True)
    with Session() as db:
        db.add(OrganizationUser(id="usr_digest", email="digest@example.test", full_name="D", org_id=SELLER["X-Org-Id"], password_hash="x", is_active=True))
        db.commit()
    make = {"kind": "scheduled_report", "name": "Weekly", "target": "digest@example.test", "schedule_cron": "0 9 * * 1", "config_json": {"hs_code": "850152", "origin": "IN"}}
    assert client.post("/v1/integrations", headers=SELLER, json=make | {"target": "stranger@example.test"}).status_code == 422
    assert client.post("/v1/integrations", headers=SELLER, json=make | {"schedule_cron": "* * * * *"}).status_code == 422
    assert client.post("/v1/integrations", headers=SELLER, json=make | {"schedule_cron": "nonsense"}).status_code == 422
    item = client.post("/v1/integrations", headers=SELLER, json=make).json()["id"]
    assert sr.run_due(Session)["due"] == 0  # not time yet
    with Session() as db:
        db.get(IntegrationSetting, item).next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert sr.run_due(Session) == {"due": 1, "sent": 1, "failed": 0}
    assert sr.run_due(Session)["due"] == 0
    to, _subject, body, files = sent[0]
    assert to == "digest@example.test" and "HS 850152" in body and b"import_value_usd" in files[0][1]
    with Session() as db:  # someone who left the company stops getting its reports
        db.get(OrganizationUser, "usr_digest").is_active = False
        db.get(IntegrationSetting, item).next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert sr.run_due(Session)["failed"] == 1 and len(sent) == 1
    client.delete(f"/v1/integrations/{item}", headers=SELLER)
    with Session() as db:
        db.query(OrganizationUser).filter(OrganizationUser.id == "usr_digest").delete()
        db.commit()


def test_webhooks_retry_then_give_up_and_are_verifiable(client, Session, order_id, monkeypatch):
    from app.services import webhook_service as wh

    monkeypatch.setattr(wh, "validate_webhook_target_url", lambda _u: (True, "ok"))
    target = f"https://erp.example/{order_id}"  # other tests leave webhooks behind, so only calls to this one count
    hook = client.post("/v1/integrations", headers=BUYER, json={"kind": "webhook", "name": "ERP", "target": target}).json()
    client.put(f"/v1/orders/{order_id}/shipment", headers=SELLER, json={"carrier": "DHL"})
    monkeypatch.setattr(settings, "enable_live_external_fetch", True)
    calls, status = [], {"code": 500}

    class Resp:
        text = "body"

        @property
        def status_code(self):
            return status["code"]

    monkeypatch.setattr(wh.httpx, "post", lambda url, content, timeout, headers: (url == target and calls.append((content, headers))) or Resp())

    def row(db):
        return db.query(WebhookDelivery).filter(WebhookDelivery.integration_id == hook["id"]).one()

    wh.deliver_due(Session)
    assert len(calls) == 1 and wh.deliver_due(Session) == 0  # waits before retrying
    content, headers = calls[0]
    stamp, sig = (p.split("=")[1] for p in headers["X-TradeBridge-Signature"].split(","))
    assert sig == hmac.new(hook["config_json"]["token_hash"].encode(), f"{stamp}.".encode() + content, hashlib.sha256).hexdigest()
    assert json.loads(content)["event"] == "tradebridge.shipment_updated"

    def due_now():
        with Session() as db:
            row(db).next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()

    for _ in range(5):
        due_now()
        wh.deliver_due(Session)
    with Session() as db:
        assert (row(db).delivery_status, row(db).attempts) == ("failed", 6)
        row(db).delivery_status = "queued"
        row(db).attempts = 1
        db.commit()
    status["code"] = 204
    due_now()
    wh.deliver_due(Session)
    with Session() as db:
        assert row(db).delivery_status == "delivered" and row(db).next_attempt_at is None
    client.delete(f"/v1/integrations/{hook['id']}", headers=BUYER)


# ---- registers


def test_registry_checks_compare_name_and_country(client, Session, monkeypatch):
    from app.services import registry_check as rc

    lei = "529900T8BM49AURSDO55"
    assert rc.valid_lei(lei) and not rc.valid_lei(lei[:-1] + "6")
    assert rc.name_similarity("Kovai Motors Pvt Ltd", "KOVAI MOTORS PRIVATE LIMITED") == 1.0
    entity = {"legalName": {"name": "Ubisecure Oy"}, "legalAddress": {"country": "FI"}, "status": "ACTIVE"}

    class Resp:
        def __init__(self, code, data):
            self.status_code, self._d = code, data

        def json(self):
            return self._d

    answer = {"r": Resp(200, {"data": {"attributes": {"entity": entity, "registration": {"status": "ISSUED"}}}})}
    monkeypatch.setattr(rc.httpx, "get", lambda *a, **k: answer["r"])
    assert rc.check_lei(lei, "Ubisecure", "FI")["matches"] is True
    monkeypatch.setattr(settings, "enable_live_external_fetch", True)
    url = f"/v1/companies/{SELLER['X-Org-Id']}/kyb/registry"
    wrong = client.post(url, headers=SELLER, json={"lei": lei}).json()["lei_check"]
    assert wrong["found"] and not wrong["matches"] and "FI" in wrong["note"]
    assert client.post(url, headers=BUYER, json={"lei": lei}).status_code == 403
    assert client.post(url, headers=SELLER, json={"lei": "../../etc/passwd"}).status_code == 422
    assert client.post(url, headers=SELLER, json={"vat_number": "US123456"}).status_code == 422
    answer["r"] = Resp(200, {"isValid": False, "userError": "MS_UNAVAILABLE"})
    assert client.post(url, headers=SELLER, json={"vat_number": "IE6388047V"}).status_code == 503  # an outage is not a failed check
    answer["r"] = Resp(200, {"isValid": True, "userError": "VALID", "name": "---"})
    assert rc.check_vat("IE6388047V", "Anything", "IE")["matches"] is False
    with Session() as db:
        db.get(Company, SELLER["X-Org-Id"]).registry_refs = {}
        db.commit()


# ---- calculators and reports


def test_origin_rules(client):
    base = {"hs_code": "850152", "fob_value_usd": 100}
    r = client.post("/v1/origin/check", json=base | {"non_originating": [{"hs_code": "850300", "value_usd": 40}, {"hs_code": "850110", "value_usd": 8}],
                                                     "min_value_content_pct": 50, "tariff_shift": "heading", "tolerance_pct": 10}).json()
    assert r["value_content_pct"] == 52 and r["all_passed"] is True  # 850110 does not shift, but is within 10%
    r = client.post("/v1/origin/check", json=base | {"non_originating": [{"hs_code": "850110", "value_usd": 11}], "tariff_shift": "heading", "tolerance_pct": 10}).json()
    assert r["all_passed"] is False
    assert client.post("/v1/origin/check", json=base | {"non_originating": [{"hs_code": "850300", "value_usd": 1}]}).json()["all_passed"] is None  # no rule given
    assert client.post("/v1/origin/check", json=base | {"non_originating": [{"hs_code": "850300", "value_usd": 101}]}).status_code == 422


def test_additional_duty_is_added_once_and_labelled(client):
    base = {"origin_country": "IN", "destination_country": "US", "hs_code": "850152", "quantity": 100, "unit_factory_cost_usd": 100, "incoterm": "DDP"}
    a, b = client.post("/v1/landed-cost", json=base).json(), client.post("/v1/landed-cost", json=base | {"additional_duty_pct": 25}).json()
    line = next(li for li in b["line_items"] if li["component"] == "Additional Duty (25%)")
    assert line["source_id"] == "USER_INPUT" and not any("Additional Duty (" in li["component"] for li in a["line_items"])
    assert b["total_landed_cost_usd"] - a["total_landed_cost_usd"] == pytest.approx(line["total_usd"], abs=0.02)
    assert b["quoted_price_total_usd"] - a["quoted_price_total_usd"] == pytest.approx(line["total_usd"], abs=0.02)
    assert sum(li["total_usd"] for li in b["line_items"]) == pytest.approx(b["total_landed_cost_usd"], abs=0.1)


@pytest.mark.parametrize("destination, basis", [("CA", "FOB"), ("ZA", "FOB"), ("DE", "CIF")])
def test_additional_duty_uses_the_countrys_duty_value_and_is_taxed(client, destination, basis):
    base = {"origin_country": "IN", "destination_country": destination, "hs_code": "850152", "quantity": 100, "unit_factory_cost_usd": 100, "incoterm": "DDP"}
    a, b = client.post("/v1/landed-cost", json=base).json(), client.post("/v1/landed-cost", json=base | {"additional_duty_pct": 25}).json()
    lines = {li["component"]: li["total_usd"] for li in b["line_items"]}
    extra = lines["Additional Duty (25%)"]
    before_duty = sum(li["total_usd"] for li in b["line_items"][: [li["component"].startswith("Import Customs Duty") for li in b["line_items"]].index(True)])
    value = before_duty - (lines["International Ocean/Air Freight"] + lines["Marine Cargo Insurance"] if basis == "FOB" else 0)
    assert extra == pytest.approx(value * 0.25, abs=0.05)
    assert b["recoverable_vat_total_usd"] - a["recoverable_vat_total_usd"] == pytest.approx(extra * b["recoverable_vat"]["rate_pct"] / 100, abs=0.05)


def test_seasonality_shows_only_complete_measured_years(client, Session, monkeypatch):
    from app.services import seasonality

    report = lambda: client.get("/v1/reports/overview?hs_code=850152&origin=IN").json()
    assert report()["seasonality_heatmap"] == []

    def fake_fetch(db, _hs, _markets, year):
        if year != date.today().year - 2:
            raise RuntimeError("the newest year is not available")
        db.add_all([MonthlyImport(reporter_iso2="DE", hs_code="850152", period=f"2024{m:02d}", value_usd=200 if m <= 3 else 100) for m in range(1, 13)])
        db.add_all([MonthlyImport(reporter_iso2="GB", hs_code="850152", period=f"2024{m:02d}", value_usd=100) for m in range(1, 12)])  # one month missing
        db.commit()

    monkeypatch.setattr(seasonality, "fetch_year", fake_fetch)
    try:
        seasonality.refresh_in_background(Session, "850152", ["DE", "GB"])  # must also drop the cached empty report
        rows = report()["seasonality_heatmap"]
        assert {r["iso2"] for r in rows} == {"DE"}
        assert [r["index_pct"] for r in rows] == [160, 80, 80, 80] and rows[0]["year"] == "2024"
    finally:
        with Session() as db:
            db.query(MonthlyImport).delete()
            db.commit()


def test_incoterm_heatmap_is_calculated_from_the_landed_cost(client):
    r = client.get("/v1/reports/overview?hs_code=850152&origin=IN").json()
    bar, heat = r["landed_cost_stacked_bar"][0], r["margin_heatmap"][0]
    assert bar["iso2"] == heat["iso2"] and "margin" not in bar and heat["FOB"] < heat["CIF"] < heat["DDP"]
    total = client.post("/v1/landed-cost", json={"origin_country": "IN", "destination_country": bar["iso2"], "hs_code": "850152", "quantity": 1000,
                                                "unit_factory_cost_usd": 100, "unit_weight_kg": 18, "incoterm": "DDP"}).json()["landed_cost_per_unit_usd"]
    assert heat["DDP"] == pytest.approx(total - 100, abs=0.2)


def test_freight_estimate_matches_the_landed_cost_calculator(client):
    q = client.post("/v1/freight/quotes", json={"origin_country": "DE", "destination_country": "GB", "total_weight_kg": 18000}).json()
    lc = client.post("/v1/landed-cost", json={"origin_country": "DE", "destination_country": "GB", "hs_code": "850152", "quantity": 1000, "unit_weight_kg": 18}).json()
    assert q["estimated_freight_usd"] == next(li["total_usd"] for li in lc["line_items"] if li["component"] == "International Ocean/Air Freight")


def test_risk_names_what_it_does_not_know(client, Session):
    ask = lambda **k: client.post("/v1/risk/assess", json={"destination_country": "GB", "payment_method": "LC", "transaction_value_usd": 1000} | k).json()
    blank = ask()
    assert any("counterparty" in u for u in blank["not_assessed"])
    assert ask(payment_method="OPEN_ACCOUNT", transaction_value_usd=90000)["composite_risk_score"] > ask(payment_method="OPEN_ACCOUNT")["composite_risk_score"]
    known = ask(company_id=BUYER["X-Org-Id"])
    assert "Counterparty" in [f["factor"] for f in known["factors"]]
    assert ask(destination_country="KP")["composite_risk_score"] == 100


def test_eu_quotas_are_parsed_and_mentioned(client, Session):
    from scripts.ingest_eu_taric import quotas

    row = lambda **k: {"A": "8501520010", "C": "090001", "D": "01-01-2026", "E": "", "J": "10.500 % + 0.000 EUR TNE", "K": "1008", "L": "122"} | k
    rows, skipped = quotas([row(), row(K="IN", L="143", C="090002", J="0.000 % "), row(E="31-01-2026", C="090003"), row(K="9999", C="090004"), row(L="103"),
                            row(A="8500000000", C="090005")], date(2026, 12, 24))
    assert skipped == 1
    assert {(r["origin_iso2"], r["order_number"], r["in_quota_duty"]) for r in rows} == {("**", "090001", "10.5% + 0 EUR TNE"), ("IN", "090002", "0%")}
    with Session() as db:
        db.add_all([TariffQuota(**r) for r in rows])
        db.commit()
    try:
        ask = lambda dest: " ".join(client.post("/v1/landed-cost", json={"origin_country": "IN", "destination_country": dest, "hs_code": "850152"}).json()["warnings"])
        assert "090001" in ask("DE") and "090002 (0%)" in ask("DE") and "EU tariff quota" not in ask("GB")
    finally:
        with Session() as db:
            db.query(TariffQuota).delete()
            db.commit()


# ---- billing


@pytest.fixture
def stripe(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_x")
    monkeypatch.setattr(settings, "stripe_prices", {"starter": "price_s"})


def _event(client, body: dict, secret="whsec_x", at=None):
    raw, t = json.dumps(body), int(at or time.time())
    sig = hmac.new(secret.encode(), f"{t}.{raw}".encode(), hashlib.sha256).hexdigest()
    return client.post("/v1/billing/stripe-webhook", content=raw, headers={"Stripe-Signature": f"t={t},v1={sig}"})


def test_billing_is_off_without_a_key(client):
    assert client.get("/v1/billing", headers=SELLER).json() == {"enabled": False}
    assert client.post("/v1/billing/checkout", headers=SELLER, json={"plan": "starter"}).status_code == 404
    assert _event(client, {}).status_code == 404


def test_plan_follows_signed_events_in_order_and_sets_limits(client, Session, outsider, stripe):
    org = outsider["X-Org-Id"]
    ev = lambda kind, created, status="active", sub="sub_1": {"id": "evt", "type": f"customer.subscription.{kind}", "created": created, "data": {"object": {
        "id": sub, "status": status, "customer": "cus_1", "metadata": {"org_id": org}, "items": {"data": [{"price": {"id": "price_s"}, "current_period_end": 1900000000}]}}}}
    plan = lambda: client.get("/v1/billing", headers=outsider).json()["plan"]
    assert _event(client, ev("created", 100), secret="wrong").status_code == 400
    assert _event(client, ev("created", 100), at=time.time() - 4000).status_code == 400
    assert plan() == "free"
    alert = {"name": "a1", "kind": "restriction_change", "destination_iso2": "GB"}
    codes = [client.post("/v1/alerts", headers=outsider, json=alert).status_code for _ in range(6)]
    assert codes == [200] * 5 + [402]
    assert _event(client, ev("created", 100)).json() == {"applied": True}
    assert plan() == "starter" and client.post("/v1/alerts", headers=outsider, json=alert).status_code == 200
    _event(client, ev("deleted", 300))
    assert plan() == "free"
    assert _event(client, ev("updated", 200)).json() == {"applied": False}  # late, older event
    assert plan() == "free"
    _event(client, ev("created", 400, sub="sub_2"))
    _event(client, ev("deleted", 500, sub="sub_1"))
    assert plan() == "starter"
    with Session() as db:
        assert db.get(OrgSubscription, org).stripe_subscription_id == "sub_2"


def test_cancellation_and_old_subscriptions_are_handled_when_prices_change(client, Session, outsider, stripe):
    org = outsider["X-Org-Id"]
    ev = lambda kind, created, status="active", sub="sub_1", price="price_s": {"id": "evt", "type": f"customer.subscription.{kind}", "created": created, "data": {"object": {
        "id": sub, "status": status, "customer": "cus_1", "metadata": {"org_id": org}, "items": {"data": [{"price": {"id": price}}]}}}}
    plan = lambda: client.get("/v1/billing", headers=outsider).json()["plan"]
    with Session() as db:  # the fixture's organization may already have a plan from another test
        db.query(OrgSubscription).filter(OrgSubscription.org_id == org).delete()
        db.commit()
    assert _event(client, ev("created", 100, price="price_unknown")).json() == {"applied": False}  # nothing known to grant
    _event(client, ev("created", 200))
    # Another subscription failing or ending must not take away the one that is paid for.
    assert _event(client, ev("updated", 300, status="incomplete_expired", sub="sub_0")).json() == {"applied": False}
    assert plan() == "starter"
    # The plan's price was replaced in the settings: the old price id is no longer listed, but ending it must still count.
    assert _event(client, ev("updated", 400, price="price_old")).json() == {"applied": True} and plan() == "starter"
    assert _event(client, ev("deleted", 500, price="price_old")).json() == {"applied": True}
    assert plan() == "free"
    _event(client, ev("created", 600, sub="sub_2"))  # subscribing again works
    assert plan() == "starter"


def test_only_the_owner_can_start_checkout(client, stripe):
    assert client.post("/v1/billing/checkout", headers=SELLER, json={"plan": "starter"}).status_code == 403
