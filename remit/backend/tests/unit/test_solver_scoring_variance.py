from datetime import date, timedelta

from app.config import get_settings
from app.models import BankTxn, Customer, Invoice
from app.services.candidates import identify_customer, select_candidates
from app.services.extractor import RuleBasedExtractor
from app.services.scoring import score_subsets
from app.services.solver import find_candidate_subsets
from app.services.variance import classify_variance


def test_variance_classifications() -> None:
    settings = get_settings()
    assert classify_variance(10_000, 10_000, settings).variance_type == "EXACT"
    tds = classify_variance(4_900_000, 5_000_000, settings)
    assert tds.variance_type == "SHORT"
    assert "2% TDS" in tds.reason

    bank_fee = classify_variance(4_975_000, 5_000_000, settings)
    assert bank_fee.reason == "Possible bank charge"

    rounding = classify_variance(4_999_500, 5_000_000, settings)
    assert rounding.reason == "Minor rounding difference"

    excess = classify_variance(3_700_000, 3_500_000, settings)
    assert excess.variance_type == "EXCESS"


def test_headline_demo_abc_traders_review_band(db_session) -> None:
    settings = get_settings()
    customers = db_session.query(Customer).all()
    open_invoices = db_session.query(Invoice).filter(Invoice.status.in_(["open", "partial"])).all()
    all_nos = {i.invoice_no for i in db_session.query(Invoice).all()}
    txn = db_session.query(BankTxn).filter(BankTxn.external_ref == "UTR-1001").one()

    cm = identify_customer(txn.payer_name, txn.payer_account, customers, settings)
    assert cm.customer is not None
    assert cm.customer.name == "ABC Traders"

    cands, widened, cap_hit = select_candidates(cm, open_invoices, settings)
    assert not widened
    subsets = find_candidate_subsets(cands, txn.amount_paise, settings, cap_hit)
    refs = RuleBasedExtractor().extract(txn.note, all_nos).invoice_refs
    scored = score_subsets(
        subsets, txn.amount_paise, txn.txn_date, refs, all_nos, cm, widened, settings
    )

    assert len(scored) >= 1
    top = scored[0]
    matched_nos = sorted(i.invoice_no for i in top.subset.invoices)
    assert matched_nos == ["INV-1041", "INV-1047", "INV-1052"]
    assert top.variance.variance_type == "SHORT"
    assert top.variance.variance_paise == -500_000  # ₹5,000 short
    assert top.routing == "REVIEW"


def test_large_candidate_set_dp_performance() -> None:
    settings = get_settings()
    today = date.today()
    cands = [
        Invoice(
            id=i,
            invoice_no=f"INV-{8000+i}",
            customer_id=1,
            amount_paise=(i % 10 + 1) * 100_000,
            paid_paise=0,
            issue_date=today - timedelta(days=30),
            due_date=today - timedelta(days=5),
            status="open",
        )
        for i in range(1, 55)
    ]
    # Capped at 30 candidates -> uses DP
    cm_invs = cands[: settings.max_candidates]
    subsets = find_candidate_subsets(cm_invs, 1_500_000, settings, candidate_cap_hit=True)
    assert len(subsets) > 0
    assert all(s.cap_hit for s in subsets)
