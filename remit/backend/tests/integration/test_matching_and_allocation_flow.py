import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import create_app
from app.models import Customer, Invoice, Suggestion
from app.seed.data import reset_and_seed


@pytest.fixture()
def client_and_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        reset_and_seed(db)

    app = create_app()

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSession


def test_full_import_match_approve_and_idempotency(client_and_db) -> None:
    client, _ = client_and_db

    inv_csv = (
        "invoice_no,customer_name,amount,issue_date,due_date,status\n"
        "INV-9100,Test Corp,15000,2026-11-01,2026-11-15,open\n"
    )
    resp_inv = client.post(
        "/api/v1/imports/invoices",
        files={"file": ("invoices.csv", io.BytesIO(inv_csv.encode()), "text/csv")},
    )
    assert resp_inv.status_code == 200
    assert resp_inv.json()["inserted"] == 1

    bank_csv = (
        "external_ref,amount,payer_name,note,txn_date\n"
        "UTR-9100,\"15,000\",Test Corp,INV-9100,2026-12-01\n"
    )
    resp_bank = client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("bank.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
    )
    assert resp_bank.status_code == 200
    assert resp_bank.json()["inserted"] == 1

    # Duplicate import is skipped
    resp_dup = client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("bank.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
    )
    assert resp_dup.json()["duplicates"] == 1
    assert resp_dup.json()["inserted"] == 0

    # Find imported txn and match
    txns = client.get("/api/v1/transactions?q=UTR-9100").json()["items"]
    assert len(txns) == 1
    txn_id = txns[0]["id"]

    suggs = client.post(f"/api/v1/transactions/{txn_id}/match").json()
    assert len(suggs) == 1
    sugg_id = suggs[0]["id"]

    # First approve
    app1 = client.post(f"/api/v1/suggestions/{sugg_id}/approve").json()
    assert app1["status"] == "approved"
    assert app1["idempotent_replay"] is False

    # Second approve (idempotent)
    app2 = client.post(f"/api/v1/suggestions/{sugg_id}/approve").json()
    assert app2["status"] == "approved"
    assert app2["idempotent_replay"] is True


def test_stale_suggestion_returns_409(client_and_db) -> None:
    client, TestingSession = client_and_db
    client.post("/api/v1/match-all")

    txns = client.get("/api/v1/transactions?q=UTR-1008").json()["items"]
    sugg_id = txns[0]["best_suggestion"]["id"]
    inv_id = txns[0]["best_suggestion"]["invoice_ids"][0]

    # Mutate invoice outside suggestion
    with TestingSession() as db:
        inv = db.query(Invoice).filter(Invoice.id == inv_id).one()
        inv.version += 1
        db.commit()

    resp = client.post(f"/api/v1/suggestions/{sugg_id}/approve")
    assert resp.status_code == 409
    assert resp.json()["code"] == "STALE_SUGGESTION"


def test_edited_allocation_requires_variance_ack(client_and_db) -> None:
    client, _ = client_and_db
    client.post("/api/v1/match-all")
    txns = client.get("/api/v1/transactions?q=UTR-1001").json()["items"]
    sugg = txns[0]["best_suggestion"]
    # Drop one invoice so total changes from 150k to 110k (differs from 145k)
    edited_ids = sugg["invoice_ids"][:2]

    resp_no_ack = client.post(
        f"/api/v1/suggestions/{sugg['id']}/approve",
        json={"invoice_ids": edited_ids, "acknowledge_variance": False},
    )
    assert resp_no_ack.status_code == 422

    resp_ack = client.post(
        f"/api/v1/suggestions/{sugg['id']}/approve",
        json={"invoice_ids": edited_ids, "acknowledge_variance": True},
    )
    assert resp_ack.status_code == 200
    assert resp_ack.json()["status"] == "approved"


def test_excess_payment_adds_customer_credit_and_learns_alias(client_and_db) -> None:
    client, TestingSession = client_and_db
    client.post("/api/v1/match-all")
    txns = client.get("/api/v1/transactions?q=UTR-1007").json()["items"]
    sugg = txns[0]["best_suggestion"]

    resp = client.post(f"/api/v1/suggestions/{sugg['id']}/approve")
    assert resp.status_code == 200
    assert resp.json()["credit_added_paise"] == 150_000  # ₹1,500 excess

    with TestingSession() as db:
        cust = db.query(Customer).filter(Customer.name == "Deccan Pharma").one()
        assert cust.credit_balance_paise == 150_000


def test_reject_and_rerun_matching(client_and_db) -> None:
    client, _ = client_and_db
    client.post("/api/v1/match-all")
    txns = client.get("/api/v1/transactions?q=UTR-1008").json()["items"]
    txn_id = txns[0]["id"]
    sugg_id = txns[0]["best_suggestion"]["id"]

    rej = client.post(f"/api/v1/suggestions/{sugg_id}/reject")
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    rerun = client.post(f"/api/v1/transactions/{txn_id}/match")
    assert rerun.status_code == 200
    assert len(rerun.json()) >= 1


def test_overlapping_pending_suggestion_invalidated(client_and_db) -> None:
    client, TestingSession = client_and_db
    # UTR-1008 matches INV-5001; create a second txn also matching INV-5001
    bank_csv = (
        "external_ref,amount,payer_name,note,txn_date\n"
        "UTR-OVERLAP,42000,Metro Logistics,INV-5001,2026-12-02\n"
    )
    client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("b.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
    )
    client.post("/api/v1/match-all")

    t1 = client.get("/api/v1/transactions?q=UTR-1008").json()["items"][0]
    t2 = client.get("/api/v1/transactions?q=UTR-OVERLAP").json()["items"][0]
    s1_id = t1["best_suggestion"]["id"]
    s2_id = t2["best_suggestion"]["id"]

    assert client.post(f"/api/v1/suggestions/{s1_id}/approve").status_code == 200

    with TestingSession() as db:
        s2 = db.query(Suggestion).filter(Suggestion.id == s2_id).one()
        assert s2.status == "stale"
