#!/usr/bin/env python3
"""Simulate signed bank feed webhook events against a running Remit API."""

import argparse
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from datetime import date


def sign_payload(secret: str, ts: str, body: bytes) -> str:
    msg = f"{ts}.".encode() + body
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def send_event(
    base_url: str,
    provider_id: str,
    secret: str,
    idemp_key: str,
    payload: dict,
    ts_offset_sec: int = 0,
) -> tuple[int, str]:
    body = json.dumps(payload).encode("utf-8")
    ts = str(int(time.time()) + ts_offset_sec)
    sig = sign_payload(secret, ts, body)
    req = urllib.request.Request(
        f"{base_url}/api/v1/feeds/{provider_id}/webhook",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Remit-Signature": f"sha256={sig}",
            "X-Remit-Timestamp": ts,
            "X-Idempotency-Key": idemp_key,
        },
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate signed bank feed webhooks")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--secret", default="remit-webhook-dev-secret-change-in-prod")
    args = parser.parse_args()

    today = date.today().isoformat()
    valid_payload = {
        "events": [
            {
                "external_ref": f"UTR-SIM-{int(time.time())}",
                "amount": "42000",
                "currency": "INR",
                "payer_name": "Metro Logistics",
                "note": "INV-5001",
                "txn_date": today,
            }
        ]
    }
    k1 = f"sim-valid-{int(time.time())}"
    print("1. Valid credit:", send_event(args.url, "mock_bank", args.secret, k1, valid_payload))
    print(
        "2. Duplicate delivery:", send_event(args.url, "mock_bank", args.secret, k1, valid_payload)
    )
    print(
        "3. Replayed timestamp (-600s):",
        send_event(
            args.url, "mock_bank", args.secret, f"{k1}-old", valid_payload, ts_offset_sec=-600
        ),
    )
    malformed = {"events": [{"external_ref": "", "amount": "bad", "payer_name": ""}]}
    print(
        "4. Malformed payload (dead_letter):",
        send_event(args.url, "mock_bank", args.secret, f"{k1}-bad", malformed),
    )


if __name__ == "__main__":
    main()
