import json
import time
from datetime import date

from app.config import get_settings
from app.models import Invoice
from app.services.feed_worker import compute_webhook_signature


def _signed_headers(secret: str, body: bytes, idemp: str, ts_offset: int = 0) -> dict[str, str]:
    ts = str(int(time.time()) + ts_offset)
    sig = compute_webhook_signature(secret, ts, body)
    return {
        "Content-Type": "application/json",
        "X-Remit-Signature": f"sha256={sig}",
        "X-Remit-Timestamp": ts,
        "X-Idempotency-Key": idemp,
    }


def test_webhook_security_checks(client_and_db) -> None:
    client, _ = client_and_db
    secret = get_settings().bank_feed_webhook_secret
    body = json.dumps({"events": []}).encode()

    # Bad signature
    hdrs = _signed_headers("wrong-secret", body, "k-bad-sig")
    assert (
        client.post("/api/v1/feeds/mock_bank/webhook", content=body, headers=hdrs).status_code
        == 401
    )

    # Replayed / clock-skewed timestamp
    hdrs_old = _signed_headers(secret, body, "k-old", ts_offset=-600)
    assert (
        client.post("/api/v1/feeds/mock_bank/webhook", content=body, headers=hdrs_old).status_code
        == 401
    )

    # Unknown provider
    hdrs_ok = _signed_headers(secret, body, "k-unk")
    assert (
        client.post("/api/v1/feeds/unknown_bank/webhook", content=body, headers=hdrs_ok).status_code
        == 404
    )

    # Oversized payload
    big_body = (" " * 300_000).encode()
    hdrs_big = _signed_headers(secret, big_body, "k-big")
    assert (
        client.post(
            "/api/v1/feeds/mock_bank/webhook", content=big_body, headers=hdrs_big
        ).status_code
        == 422
    )


def test_webhook_ingestion_dedupe_partial_batch_and_dead_letter(
    client_and_db, admin_headers
) -> None:
    client, _ = client_and_db
    secret = get_settings().bank_feed_webhook_secret
    today = date.today().isoformat()

    # Partial batch: 1 valid credit + 1 malformed row
    payload = {
        "events": [
            {
                "external_ref": "UTR-FEED-1",
                "amount": "42000",
                "currency": "INR",
                "payer_name": "Metro Logistics",
                "note": "INV-5001",
                "txn_date": today,
            },
            {"external_ref": "", "amount": "not-a-number", "payer_name": ""},
        ]
    }
    body = json.dumps(payload).encode()
    hdrs = _signed_headers(secret, body, "idemp-1")

    r1 = client.post("/api/v1/feeds/mock_bank/webhook", content=body, headers=hdrs)
    assert r1.status_code == 202
    assert r1.json()["duplicate"] is False

    # Duplicate delivery with same idempotency key
    r2 = client.post("/api/v1/feeds/mock_bank/webhook", content=body, headers=hdrs)
    assert r2.status_code == 202
    assert r2.json()["duplicate"] is True

    # Verify auto-matched as suggested (never auto-approved)
    txn = client.get("/api/v1/transactions?q=UTR-FEED-1", headers=admin_headers).json()["items"][0]
    assert txn["status"] == "suggested"

    # Malformed batch -> dead_letter
    bad_body = json.dumps({"events": [{"external_ref": "", "amount": "bad"}]}).encode()
    r_bad = client.post(
        "/api/v1/feeds/mock_bank/webhook",
        content=bad_body,
        headers=_signed_headers(secret, bad_body, "idemp-bad"),
    )
    assert r_bad.status_code == 202
    ev_id = r_bad.json()["event_id"]
    ev_detail = client.get(f"/api/v1/feeds/events/{ev_id}", headers=admin_headers).json()
    assert ev_detail["status"] == "dead_letter"

    # Manual retry endpoint
    r_retry = client.post(f"/api/v1/feeds/events/{ev_id}/retry", headers=admin_headers)
    assert r_retry.status_code == 200


def test_reversal_reopens_approved_allocation(client_and_db, admin_headers) -> None:
    client, TestingSession = client_and_db
    secret = get_settings().bank_feed_webhook_secret
    today = date.today().isoformat()

    # Match and approve UTR-1008 (INV-5001, ₹42,000)
    client.post("/api/v1/match-all", headers=admin_headers)
    t = client.get("/api/v1/transactions?q=UTR-1008", headers=admin_headers).json()["items"][0]
    client.post(f"/api/v1/suggestions/{t['best_suggestion']['id']}/approve", headers=admin_headers)

    with TestingSession() as db:
        assert db.query(Invoice).filter(Invoice.invoice_no == "INV-5001").one().status == "paid"

    # Send reversal webhook for UTR-1008
    rev_body = json.dumps(
        {
            "events": [
                {
                    "external_ref": "UTR-1008-REV",
                    "amount": "42000",
                    "currency": "INR",
                    "payer_name": "Metro Logistics",
                    "note": "chargeback",
                    "txn_date": today,
                    "type": "reversal",
                    "reversed_ref": "UTR-1008",
                }
            ]
        }
    ).encode()
    r_rev = client.post(
        "/api/v1/feeds/mock_bank/webhook",
        content=rev_body,
        headers=_signed_headers(secret, rev_body, "idemp-rev-1"),
    )
    assert r_rev.status_code == 202

    with TestingSession() as db:
        inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-5001").one()
        assert inv.status == "open"
        assert inv.paid_paise == 0


def test_aa_mock_provider_parses_assumed_schema(client_and_db, admin_headers) -> None:
    client, _ = client_and_db
    secret = get_settings().bank_feed_webhook_secret
    today = date.today().isoformat()
    aa_body = json.dumps(
        {
            "fipId": "DEMO-FIP",
            "accounts": [
                {
                    "maskedAccNumber": "ICICI-3310",
                    "transactions": [
                        {
                            "txnId": "AA-TXN-1",
                            "amount": "110000",
                            "currency": "INR",
                            "narration": "INV-2001 and INV-2002",
                            "counterparty": "Sunrise Retail",
                            "valueDate": today,
                            "type": "CREDIT",
                        }
                    ],
                }
            ],
        }
    ).encode()
    r = client.post(
        "/api/v1/feeds/aa_mock/webhook",
        content=aa_body,
        headers=_signed_headers(secret, aa_body, "idemp-aa-1"),
    )
    assert r.status_code == 202
    status_list = client.get("/api/v1/feeds/status", headers=admin_headers).json()
    assert any(s["provider_id"] == "aa_mock" and s["processed"] == 1 for s in status_list)
