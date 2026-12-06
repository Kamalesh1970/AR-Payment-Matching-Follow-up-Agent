from datetime import date, timedelta

from app.models import Invoice


def test_followup_stages_disputed_missing_email_and_snooze(
    client_and_db, admin_headers
) -> None:
    client, TestingSession = client_and_db

    overdue_groups = client.get("/api/v1/followups/overdue", headers=admin_headers).json()
    assert len(overdue_groups) > 0

    all_overdue_nos = {inv["invoice_no"] for g in overdue_groups for inv in g["invoices"]}
    assert "INV-2005" not in all_overdue_nos

    with TestingSession() as db:
        disputed = db.query(Invoice).filter(Invoice.invoice_no == "INV-2005").one()
        no_email_inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-4001").one()
        ptp_inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-4002").one()
        gentle_inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-1052").one()
        firm_inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-1047").one()
        esc_inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-1041").one()

    r_disp = client.post(f"/api/v1/followups/{disputed.id}/draft", headers=admin_headers)
    assert r_disp.status_code == 409

    r_no_email = client.post(f"/api/v1/followups/{no_email_inv.id}/draft", headers=admin_headers)
    assert r_no_email.status_code == 200
    assert r_no_email.json()["missing_email_warning"] is True
    assert r_no_email.json()["draft_only"] is True

    assert (
        client.post(f"/api/v1/followups/{gentle_inv.id}/draft", headers=admin_headers).json()[
            "stage"
        ]
        == "gentle"
    )
    assert (
        client.post(f"/api/v1/followups/{firm_inv.id}/draft", headers=admin_headers).json()[
            "stage"
        ]
        == "firm"
    )
    assert (
        client.post(f"/api/v1/followups/{esc_inv.id}/draft", headers=admin_headers).json()[
            "stage"
        ]
        == "escalate"
    )

    future = (date.today() + timedelta(days=10)).isoformat()
    r_snooze = client.post(
        f"/api/v1/followups/{ptp_inv.id}/snooze",
        json={"promise_to_pay_date": future},
        headers=admin_headers,
    )
    assert r_snooze.status_code == 200
    assert r_snooze.json()["promise_to_pay_date"] == future

    with TestingSession() as db:
        inv = db.query(Invoice).filter(Invoice.id == gentle_inv.id).one()
        inv.version += 1
        db.commit()

    refreshed = client.get("/api/v1/followups/overdue", headers=admin_headers).json()
    gentle_row = next(i for g in refreshed for i in g["invoices"] if i["id"] == gentle_inv.id)
    assert gentle_row["has_stale_draft"] is True


def test_metrics_and_audit_endpoints(client_and_db, admin_headers) -> None:
    client, _ = client_and_db
    client.post("/api/v1/match-all", headers=admin_headers)
    metrics = client.get("/api/v1/metrics", headers=admin_headers).json()
    assert metrics["total_txns"] == 12
    assert metrics["open_receivables_paise"] > 0

    audit = client.get("/api/v1/audit", headers=admin_headers).json()
    assert audit["total"] > 0
