import io
from datetime import date, timedelta

from app.models import Allocation, Customer, FxRate, Invoice


def test_cross_currency_match_approve_and_reporting(client_and_db, admin_headers) -> None:
    client, TestingSession = client_and_db

    # Import USD invoice for ABC Traders and USD->INR rate
    inv_csv = (
        "invoice_no,customer_name,amount,currency,issue_date,due_date,status\n"
        "INV-USD1,ABC Traders,1000.00,USD,2026-11-01,2026-11-15,open\n"
    )
    assert (
        client.post(
            "/api/v1/imports/invoices",
            files={"file": ("inv.csv", io.BytesIO(inv_csv.encode()), "text/csv")},
            headers=admin_headers,
        ).status_code
        == 200
    )

    today_str = date.today().isoformat()
    fx_csv = f"base_currency,quote_currency,rate,as_of_date,source\nUSD,INR,84.50,{today_str},rbi\n"
    r_fx = client.post(
        "/api/v1/fx/rates/import",
        files={"file": ("fx.csv", io.BytesIO(fx_csv.encode()), "text/csv")},
        headers=admin_headers,
    )
    assert r_fx.status_code == 200
    assert r_fx.json()["inserted"] == 1

    # Import INR payment of ₹84,500 referencing INV-USD1
    bank_csv = (
        "external_ref,amount,currency,payer_name,note,txn_date\n"
        f"UTR-FX1,84500,INR,ABC Traders,INV-USD1,{today_str}\n"
    )
    client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("bank.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
        headers=admin_headers,
    )

    txn = client.get("/api/v1/transactions?q=UTR-FX1", headers=admin_headers).json()["items"][0]
    suggs = client.post(f"/api/v1/transactions/{txn['id']}/match", headers=admin_headers).json()
    assert len(suggs) >= 1
    assert suggs[0]["fx_rate_used"] == "84.50000000" or suggs[0]["fx_rate_used"] == "84.50"
    assert suggs[0]["fx_source"] in ("rbi", "manual")

    # Approve and verify allocation stores FX snapshot and invoice is paid in USD
    r_app = client.post(f"/api/v1/suggestions/{suggs[0]['id']}/approve", headers=admin_headers)
    assert r_app.status_code == 200

    with TestingSession() as db:
        inv = db.query(Invoice).filter(Invoice.invoice_no == "INV-USD1").one()
        assert inv.status == "paid"
        assert inv.paid_paise == 100_000
        alloc = db.query(Allocation).filter(Allocation.invoice_id == inv.id).one()
        assert alloc.currency == "USD"
        assert alloc.fx_rate_used is not None


def test_missing_or_stale_fx_rate_routes_to_unclear(client_and_db, admin_headers) -> None:
    client, TestingSession = client_and_db
    with TestingSession() as db:
        cust = Customer(
            name="Tokyo Imports", usual_currency="JPY", aliases_json="[]", bank_accounts_json="[]"
        )
        db.add(cust)
        db.flush()
        db.add(
            Invoice(
                invoice_no="INV-JPY1",
                customer_id=cust.id,
                amount_paise=100_000,
                currency="JPY",
                issue_date=date.today() - timedelta(days=20),
                due_date=date.today() - timedelta(days=5),
                status="open",
            )
        )
        # Remove JPY->INR rates so rate is missing
        db.query(FxRate).filter(FxRate.base_currency == "JPY").delete()
        db.commit()

    bank_csv = (
        "external_ref,amount,currency,payer_name,note,txn_date\n"
        f"UTR-JPY1,56000,INR,Tokyo Imports,INV-JPY1,{date.today().isoformat()}\n"
    )
    client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("bank.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
        headers=admin_headers,
    )
    txn = client.get("/api/v1/transactions?q=UTR-JPY1", headers=admin_headers).json()["items"][0]
    suggs = client.post(f"/api/v1/transactions/{txn['id']}/match", headers=admin_headers).json()
    assert suggs == []
    updated = client.get(f"/api/v1/transactions/{txn['id']}", headers=admin_headers).json()
    assert updated["status"] == "unapplied"


def test_same_non_base_currency_and_mismatch_penalty(client_and_db, admin_headers) -> None:
    client, TestingSession = client_and_db
    with TestingSession() as db:
        cust = Customer(
            name="Euro Partner", usual_currency="EUR", aliases_json="[]", bank_accounts_json="[]"
        )
        db.add(cust)
        db.flush()
        db.add(
            Invoice(
                invoice_no="INV-USD2",
                customer_id=cust.id,
                amount_paise=200_000,
                currency="USD",
                issue_date=date.today() - timedelta(days=20),
                due_date=date.today() - timedelta(days=5),
                status="open",
            )
        )
        db.commit()

    bank_csv = (
        "external_ref,amount,currency,payer_name,note,txn_date\n"
        f"UTR-USD2,2000,USD,Euro Partner,INV-USD2,{date.today().isoformat()}\n"
    )
    client.post(
        "/api/v1/imports/bank-statement",
        files={"file": ("bank.csv", io.BytesIO(bank_csv.encode()), "text/csv")},
        headers=admin_headers,
    )
    txn = client.get("/api/v1/transactions?q=UTR-USD2", headers=admin_headers).json()["items"][0]
    suggs = client.post(f"/api/v1/transactions/{txn['id']}/match", headers=admin_headers).json()
    assert len(suggs) == 1
    assert suggs[0]["fx_rate_used"] is None
    assert any(r["signal"] == "currency_mismatch" for r in suggs[0]["reasons"])

    # Metrics in INR shows converted amounts
    metrics = client.get("/api/v1/metrics?reporting_currency=INR", headers=admin_headers).json()
    assert metrics["reporting_currency"] == "INR"
    assert metrics["includes_converted_amounts"] is True
