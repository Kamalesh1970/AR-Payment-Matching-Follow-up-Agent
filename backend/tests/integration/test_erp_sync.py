import json
from datetime import date, timedelta

import pytest

from app.config import get_settings
from app.models import ErpOutbox, Invoice
from app.services.erp.local_file import LocalFileErpConnector
from app.services.erp.skeletons import NetSuiteConnector, ZohoBooksConnector
from app.services.erp_sync import push_outbox_item, sync_inbound_from_erp


class FailingErpConnector:
    name = "failing_erp"

    def fetch_customers(self, since=None):
        return []

    def fetch_open_invoices(self, since=None):
        return []

    def post_receipt(self, receipt):
        raise RuntimeError("ERP timeout")

    def health_check(self):
        return {"connector": self.name, "ok": False}


def test_outbox_push_and_tally_xml_on_approve(client_and_db, admin_headers, tmp_path) -> None:
    client, TestingSession = client_and_db
    client.post("/api/v1/match-all", headers=admin_headers)
    t = client.get("/api/v1/transactions?q=UTR-1008", headers=admin_headers).json()["items"][0]
    r_app = client.post(
        f"/api/v1/suggestions/{t['best_suggestion']['id']}/approve", headers=admin_headers
    )
    assert r_app.status_code == 200

    outbox = client.get("/api/v1/erp/outbox", headers=admin_headers).json()
    assert len(outbox) == 1
    assert outbox[0]["invoice_no"] == "INV-5001"
    assert outbox[0]["status"] == "acknowledged"
    assert outbox[0]["external_reference"].startswith("ERP-LF-")

    xml_resp = client.get(f"/api/v1/erp/outbox/{outbox[0]['id']}/tally-xml", headers=admin_headers)
    assert xml_resp.status_code == 200
    assert '<VOUCHER VCHTYPE="Receipt"' in xml_resp.text


def test_failed_erp_push_does_not_rollback_approval_and_opens_circuit(
    client_and_db, admin_headers
) -> None:
    client, TestingSession = client_and_db
    client.post("/api/v1/match-all", headers=admin_headers)
    t = client.get("/api/v1/transactions?q=UTR-1008", headers=admin_headers).json()["items"][0]
    client.post(f"/api/v1/suggestions/{t['best_suggestion']['id']}/approve", headers=admin_headers)

    settings = get_settings()
    failing = FailingErpConnector()
    with TestingSession() as db:
        ob = db.query(ErpOutbox).first()
        ob.status = "pending"
        db.commit()
        for _ in range(3):
            res = push_outbox_item(db, ob.id, failing, settings)
            assert res.status == "failed"
        # Invoice remains paid despite ERP failure
        assert db.query(Invoice).filter(Invoice.invoice_no == "INV-5001").one().status == "paid"


def test_inbound_erp_sync_stales_modified_or_paid_invoices(
    client_and_db, admin_headers, tmp_path
) -> None:
    client, TestingSession = client_and_db
    client.post("/api/v1/match-all", headers=admin_headers)

    inbox = tmp_path / "inbox"
    outbox = tmp_path / "outbox"
    inbox.mkdir()
    # ERP reports INV-5001 was paid directly in ERP
    (inbox / "customers.json").write_text(
        json.dumps([{"external_id": "CUST-5", "name": "Metro Logistics"}]), encoding="utf-8"
    )
    (inbox / "invoices.json").write_text(
        json.dumps(
            [
                {
                    "external_id": "ERP-5001",
                    "invoice_no": "INV-5001",
                    "customer_external_id": "CUST-5",
                    "amount_minor": 4_200_000,
                    "currency": "INR",
                    "issue_date": (date.today() - timedelta(days=44)).isoformat(),
                    "due_date": (date.today() - timedelta(days=14)).isoformat(),
                    "status": "paid",
                }
            ]
        ),
        encoding="utf-8",
    )

    connector = LocalFileErpConnector(str(inbox), str(outbox))
    with TestingSession() as db:
        summary = sync_inbound_from_erp(db, connector, get_settings())
        assert summary["conflicts"] == 1
        inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-5001").one()
        assert inv.status == "paid"


def test_erp_skeletons_raise_not_implemented() -> None:
    for conn in (ZohoBooksConnector(), NetSuiteConnector()):
        assert conn.health_check()["ok"] is False
        with pytest.raises(NotImplementedError):
            conn.fetch_open_invoices()
