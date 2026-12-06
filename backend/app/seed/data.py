import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    Allocation,
    AuditEvent,
    BankTxn,
    Customer,
    FollowupDraft,
    FxRate,
    Invoice,
    RefreshToken,
    Suggestion,
    User,
)
from app.services.auth import hash_password


def compute_dedupe_hash(amount_paise: int, txn_date: date, payer_name: str, note: str) -> str:
    raw = (
        f"{amount_paise}|{txn_date.isoformat()}|{payer_name.strip().lower()}|{note.strip().lower()}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def reset_and_seed(db: Session, today: date | None = None) -> dict[str, int]:
    ref_date = today or date.today()

    db.query(FollowupDraft).delete()
    db.query(Allocation).delete()
    db.query(Suggestion).delete()
    db.query(BankTxn).delete()
    db.query(Invoice).delete()
    db.query(Customer).delete()
    db.query(FxRate).delete()
    db.query(RefreshToken).delete()
    db.query(User).delete()
    db.query(AuditEvent).delete()
    db.flush()

    fx_rates = [
        FxRate(
            base_currency="USD",
            quote_currency="INR",
            rate=Decimal("84.50"),
            as_of_date=ref_date,
            source="manual",
        ),
        FxRate(
            base_currency="EUR",
            quote_currency="INR",
            rate=Decimal("91.20"),
            as_of_date=ref_date,
            source="manual",
        ),
        FxRate(
            base_currency="JPY",
            quote_currency="INR",
            rate=Decimal("0.56"),
            as_of_date=ref_date,
            source="manual",
        ),
    ]
    db.add_all(fx_rates)
    db.flush()

    demo_users = [
        User(email="viewer@remit.local", password_hash=hash_password("Viewer123!"), role="VIEWER"),
        User(
            email="analyst@remit.local", password_hash=hash_password("Analyst123!"), role="ANALYST"
        ),
        User(
            email="approver@remit.local",
            password_hash=hash_password("Approver123!"),
            role="APPROVER",
        ),
        User(
            email="approver2@remit.local",
            password_hash=hash_password("Approver123!"),
            role="APPROVER",
        ),
        User(email="admin@remit.local", password_hash=hash_password("Admin123!"), role="ADMIN"),
    ]
    db.add_all(demo_users)
    db.flush()

    customers = [
        Customer(
            name="ABC Traders",
            email="accounts@abctraders.in",
            aliases_json=json.dumps(["ABC TRDRS", "ABC TRADERS PVT"]),
            bank_accounts_json=json.dumps(["HDFC-8841"]),
            credit_balance_paise=0,
        ),
        Customer(
            name="Sunrise Retail",
            email="ap@sunriseretail.co.in",
            aliases_json=json.dumps(["SUNRISE RTL", "Sunrise Stores"]),
            bank_accounts_json=json.dumps(["ICICI-3310"]),
            credit_balance_paise=0,
        ),
        Customer(
            name="Kovai Electronics",
            email="finance@kovaielectronics.in",
            aliases_json=json.dumps(["KOVAI ELEC", "Kovai Systems"]),
            bank_accounts_json=json.dumps(["SBI-9021"]),
            credit_balance_paise=0,
        ),
        Customer(
            name="Deccan Pharma",
            email=None,  # Customer with no email edge case
            aliases_json=json.dumps(["DECCAN PH"]),
            bank_accounts_json=json.dumps(["AXIS-4412"]),
            credit_balance_paise=0,
        ),
        Customer(
            name="Metro Logistics",
            email="billing@metrologistics.in",
            aliases_json=json.dumps(["METRO LOG"]),
            bank_accounts_json=json.dumps(["KOTAK-1129"]),
            credit_balance_paise=0,
        ),
    ]
    db.add_all(customers)
    db.flush()

    c_abc, c_sun, c_kov, c_dec, c_met = customers

    def d(offset: int) -> date:
        return ref_date + timedelta(days=offset)

    # 25 realistic invoices (amounts in paise: ₹1 = 100 paise)
    invoices = [
        # ABC Traders (headline demo: 60k + 50k + 40k = 1,50,000 vs 1,45,000 payment)
        Invoice(
            invoice_no="INV-1041",
            customer_id=c_abc.id,
            amount_paise=6_000_000,
            issue_date=d(-55),
            due_date=d(-25),
            status="open",
        ),
        Invoice(
            invoice_no="INV-1047",
            customer_id=c_abc.id,
            amount_paise=5_000_000,
            issue_date=d(-42),
            due_date=d(-12),
            status="open",
        ),
        Invoice(
            invoice_no="INV-1052",
            customer_id=c_abc.id,
            amount_paise=4_000_000,
            issue_date=d(-34),
            due_date=d(-4),
            status="open",
        ),
        Invoice(
            invoice_no="INV-1058",
            customer_id=c_abc.id,
            amount_paise=2_500_000,
            issue_date=d(-20),
            due_date=d(10),
            status="open",
        ),
        Invoice(
            invoice_no="INV-1011",
            customer_id=c_abc.id,
            amount_paise=1_800_000,
            paid_paise=1_800_000,
            issue_date=d(-90),
            due_date=d(-60),
            status="paid",
        ),
        # Sunrise Retail (exact multi-invoice, ambiguous pair, disputed invoice)
        Invoice(
            invoice_no="INV-2001",
            customer_id=c_sun.id,
            amount_paise=6_500_000,
            issue_date=d(-65),
            due_date=d(-35),
            status="open",
        ),
        Invoice(
            invoice_no="INV-2002",
            customer_id=c_sun.id,
            amount_paise=4_500_000,
            issue_date=d(-45),
            due_date=d(-15),
            status="open",
        ),
        Invoice(
            invoice_no="INV-2003",
            customer_id=c_sun.id,
            amount_paise=3_000_000,
            issue_date=d(-25),
            due_date=d(5),
            status="open",
        ),
        Invoice(
            invoice_no="INV-2004",
            customer_id=c_sun.id,
            amount_paise=3_000_000,
            issue_date=d(-22),
            due_date=d(8),
            status="open",
        ),
        Invoice(
            invoice_no="INV-2005",
            customer_id=c_sun.id,
            amount_paise=2_200_000,
            issue_date=d(-50),
            due_date=d(-20),
            status="disputed",
            disputed_reason="Damaged goods claim",
        ),
        # Kovai Electronics (empty note, 2% TDS case, partial payment)
        Invoice(
            invoice_no="INV-3001",
            customer_id=c_kov.id,
            amount_paise=4_500_000,
            issue_date=d(-62),
            due_date=d(-32),
            status="open",
        ),
        Invoice(
            invoice_no="INV-3002",
            customer_id=c_kov.id,
            amount_paise=3_000_000,
            issue_date=d(-35),
            due_date=d(-5),
            status="open",
        ),
        Invoice(
            invoice_no="INV-3003",
            customer_id=c_kov.id,
            amount_paise=5_000_000,
            issue_date=d(-40),
            due_date=d(-10),
            status="open",
        ),
        Invoice(
            invoice_no="INV-3004",
            customer_id=c_kov.id,
            amount_paise=8_000_000,
            paid_paise=3_000_000,
            issue_date=d(-48),
            due_date=d(-18),
            status="partial",
        ),
        Invoice(
            invoice_no="INV-3005",
            customer_id=c_kov.id,
            amount_paise=1_200_000,
            issue_date=d(-15),
            due_date=d(15),
            status="open",
        ),
        # Deccan Pharma (no email, excess payment, promise-to-pay)
        Invoice(
            invoice_no="INV-4001",
            customer_id=c_dec.id,
            amount_paise=3_500_000,
            issue_date=d(-58),
            due_date=d(-28),
            status="open",
        ),
        Invoice(
            invoice_no="INV-4002",
            customer_id=c_dec.id,
            amount_paise=2_000_000,
            issue_date=d(-39),
            due_date=d(-9),
            status="open",
            promise_to_pay_date=d(5),
        ),
        Invoice(
            invoice_no="INV-4003",
            customer_id=c_dec.id,
            amount_paise=1_500_000,
            issue_date=d(-32),
            due_date=d(-2),
            status="open",
        ),
        Invoice(
            invoice_no="INV-4004",
            customer_id=c_dec.id,
            amount_paise=2_750_000,
            issue_date=d(-12),
            due_date=d(18),
            status="open",
        ),
        Invoice(
            invoice_no="INV-4005",
            customer_id=c_dec.id,
            amount_paise=-500_000,
            issue_date=d(-10),
            due_date=d(-10),
            status="open",
        ),  # Credit note
        # Metro Logistics (single exact, small partial, large set)
        Invoice(
            invoice_no="INV-5001",
            customer_id=c_met.id,
            amount_paise=4_200_000,
            issue_date=d(-44),
            due_date=d(-14),
            status="open",
        ),
        Invoice(
            invoice_no="INV-5002",
            customer_id=c_met.id,
            amount_paise=1_950_000,
            issue_date=d(-36),
            due_date=d(-6),
            status="open",
        ),
        Invoice(
            invoice_no="INV-5003",
            customer_id=c_met.id,
            amount_paise=9_000_000,
            issue_date=d(-52),
            due_date=d(-22),
            status="open",
        ),
        Invoice(
            invoice_no="INV-5004",
            customer_id=c_met.id,
            amount_paise=1_600_000,
            issue_date=d(-18),
            due_date=d(12),
            status="open",
        ),
        Invoice(
            invoice_no="INV-5005",
            customer_id=c_met.id,
            amount_paise=2_800_000,
            issue_date=d(-8),
            due_date=d(22),
            status="open",
        ),
    ]
    db.add_all(invoices)
    db.flush()

    raw_txns = [
        # 1. Headline demo: ₹1,45,000 from ABC TRDRS -> INV-1041 + 1047 + 1052 (₹5,000 SHORT)
        ("UTR-1001", 14_500_000, "ABC TRDRS", "HDFC-8841", "inv pmt oct", d(-1)),
        # 2. Exact multi-invoice with explicit references
        ("UTR-1002", 11_000_000, "Sunrise Retail", "ICICI-3310", "INV-2001 and INV-2002", d(-1)),
        # 3. Ambiguous combination (INV-2003 30k vs INV-2004 30k)
        ("UTR-1003", 3_000_000, "SUNRISE RTL", "ICICI-3310", "payment against oct bill", d(-2)),
        # 4. Empty note, multi-invoice exact (INV-3001 + INV-3002 = 75k)
        ("UTR-1004", 7_500_000, "Kovai Electronics", "SBI-9021", "", d(0)),
        # 5. Short payment with 2% TDS (INV-3003 = 50,000; 2% TDS = 1,000 -> 49,000)
        ("UTR-1005", 4_900_000, "KOVAI ELEC", "SBI-9021", "inv 3003 net of tds", d(-1)),
        # 6. Final payment on partial invoice INV-3004 (80k - 30k = 50k outstanding)
        ("UTR-1006", 5_000_000, "Kovai Electronics", "SBI-9021", "balance for inv-3004", d(0)),
        # 7. Excess payment (INV-4001 = 35k, paid 36.5k -> ₹1,500 excess credit)
        ("UTR-1007", 3_650_000, "Deccan Pharma", "AXIS-4412", "INV-4001", d(-2)),
        # 8. Exact single invoice (INV-5001 = 42k)
        ("UTR-1008", 4_200_000, "Metro Logistics", "KOTAK-1129", "INV-5001", d(-1)),
        # 9. Unknown payer with low confidence
        ("UTR-1009", 1_950_000, "Unknown Sender", None, "payment", d(-3)),
        # 10. Small partial payment smaller than smallest Metro open invoice? No, 10k < 16k
        ("UTR-1010", 1_000_000, "METRO LOG", "KOTAK-1129", "part payment on account", d(-1)),
        # 11. Note referencing already paid invoice INV-1011
        ("UTR-1011", 1_800_000, "ABC Traders", "HDFC-8841", "INV-1011", d(-4)),
        # 12. Advance payment with no matching open invoice (high amount)
        ("UTR-1012", 25_000_000, "Metro Logistics", "KOTAK-1129", "advance deposit q4", d(0)),
    ]

    for ext_ref, amt, payer, acct, note, tdate in raw_txns:
        db.add(
            BankTxn(
                external_ref=ext_ref,
                dedupe_hash=compute_dedupe_hash(amt, tdate, payer, note),
                amount_paise=amt,
                payer_name=payer,
                payer_account=acct,
                note=note,
                txn_date=tdate,
                status="unmatched",
            )
        )

    db.add(
        AuditEvent(
            actor="system",
            action="SEED_DEMO",
            entity_type="system",
            entity_id="demo",
            before_json="{}",
            after_json=json.dumps(
                {"customers": len(customers), "invoices": len(invoices), "bank_txns": len(raw_txns)}
            ),
        )
    )
    db.commit()
    return {"customers": len(customers), "invoices": len(invoices), "bank_txns": len(raw_txns)}


def seed_demo_if_empty(db: Session) -> dict[str, int] | None:
    if db.query(Customer).count() > 0:
        return None
    return reset_and_seed(db)
