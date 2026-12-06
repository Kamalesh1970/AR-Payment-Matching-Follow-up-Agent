from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.models import User
from tests.conftest import login_headers


def test_unauthenticated_rejected(client_and_db) -> None:
    client, _ = client_and_db
    assert client.get("/api/v1/transactions").status_code == 401
    assert client.post("/api/v1/match-all").status_code == 401


def test_expired_token_rejected(client_and_db) -> None:
    client, _ = client_and_db
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "1",
            "type": "access",
            "exp": int((datetime.now(UTC) - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    r = client.get("/api/v1/transactions", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_EXPIRED"


def test_refresh_rotation_and_reuse_revokes_family(client_and_db) -> None:
    client, _ = client_and_db
    r_login = client.post(
        "/api/v1/auth/login", json={"email": "analyst@remit.local", "password": "Analyst123!"}
    )
    assert r_login.status_code == 200
    rt1 = r_login.json()["refresh_token"]

    r_ref1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r_ref1.status_code == 200
    rt2 = r_ref1.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing rt1 triggers family revocation
    r_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r_reuse.status_code == 401
    assert r_reuse.json()["code"] == "TOKEN_REUSE"

    # rt2 in the same family is now revoked too
    r_after = client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert r_after.status_code == 401


def test_login_lockout_after_repeated_failures(client_and_db) -> None:
    client, _ = client_and_db
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login", json={"email": "viewer@remit.local", "password": "wrong"}
        )
        assert r.status_code == 401

    r_locked = client.post(
        "/api/v1/auth/login", json={"email": "viewer@remit.local", "password": "Viewer123!"}
    )
    assert r_locked.status_code == 429
    assert r_locked.json()["code"] == "ACCOUNT_LOCKED"


def test_role_change_and_deactivation_take_effect_immediately(
    client_and_db, admin_headers
) -> None:
    client, TestingSession = client_and_db
    viewer_hdrs = login_headers(client, "viewer@remit.local", "Viewer123!")

    # Viewer cannot run match-all
    assert client.post("/api/v1/match-all", headers=viewer_hdrs).status_code == 403

    with TestingSession() as db:
        u = db.query(User).filter(User.email == "viewer@remit.local").one()
        uid = u.id

    # Admin promotes viewer to ANALYST -> same active token now succeeds
    client.patch(f"/api/v1/admin/users/{uid}", json={"role": "ANALYST"}, headers=admin_headers)
    assert client.post("/api/v1/match-all", headers=viewer_hdrs).status_code == 200

    # Admin deactivates user -> same active token immediately gets 403
    client.patch(f"/api/v1/admin/users/{uid}", json={"is_active": False}, headers=admin_headers)
    assert client.get("/api/v1/transactions", headers=viewer_hdrs).status_code == 403


def test_analyst_limit_and_maker_checker_enforcement(client_and_db) -> None:
    client, _ = client_and_db
    analyst_hdrs = login_headers(client, "analyst@remit.local", "Analyst123!")
    approver1_hdrs = login_headers(client, "approver@remit.local", "Approver123!")
    approver2_hdrs = login_headers(client, "approver2@remit.local", "Approver123!")

    client.post("/api/v1/match-all", headers=analyst_hdrs)

    # UTR-1001 is ₹1,45,000 (> ₹1,00,000 analyst limit)
    txns = client.get("/api/v1/transactions?q=UTR-1001", headers=analyst_hdrs).json()["items"]
    sugg = txns[0]["best_suggestion"]

    r_analyst_approve = client.post(
        f"/api/v1/suggestions/{sugg['id']}/approve", headers=analyst_hdrs
    )
    assert r_analyst_approve.status_code == 403
    assert r_analyst_approve.json()["code"] == "APPROVAL_LIMIT_EXCEEDED"

    # Approver1 edits and submits above maker-checker threshold, then tries to self-approve -> 403
    edited_ids = sugg["invoice_ids"][:2]
    r_edit = client.post(
        f"/api/v1/suggestions/{sugg['id']}/edit",
        json={"invoice_ids": edited_ids, "acknowledge_variance": True},
        headers=approver1_hdrs,
    )
    assert r_edit.status_code == 200

    r_self = client.post(f"/api/v1/suggestions/{sugg['id']}/approve", headers=approver1_hdrs)
    assert r_self.status_code == 403
    assert r_self.json()["code"] == "MAKER_CHECKER_VIOLATION"

    # Different Approver2 approves successfully
    r_other = client.post(f"/api/v1/suggestions/{sugg['id']}/approve", headers=approver2_hdrs)
    assert r_other.status_code == 200
    assert r_other.json()["status"] == "approved"

    # Audit event records real user id
    audit = client.get("/api/v1/audit?entity=suggestion", headers=approver2_hdrs).json()["items"]
    assert any("approver2@remit.local" in ev["actor"] for ev in audit)

