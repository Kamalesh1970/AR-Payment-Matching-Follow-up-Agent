import json
from datetime import date

from sqlalchemy.orm import Session

from app.models import BankTxn, Customer, Invoice, Suggestion
from app.schemas.common import BankTxnOut, InvoiceOut, ReasonOut, SuggestionOut


def serialize_invoice(inv: Invoice, customer_name: str, today: date | None = None) -> InvoiceOut:
    ref_today = today or date.today()
    days_over = max(0, (ref_today - inv.due_date).days) if inv.status != "paid" else 0
    return InvoiceOut(
        id=inv.id,
        invoice_no=inv.invoice_no,
        customer_id=inv.customer_id,
        customer_name=customer_name,
        amount_paise=inv.amount_paise,
        paid_paise=inv.paid_paise,
        outstanding_paise=inv.outstanding_paise,
        currency=inv.currency,
        issue_date=inv.issue_date,
        due_date=inv.due_date,
        status=inv.status,
        disputed_reason=inv.disputed_reason,
        promise_to_pay_date=inv.promise_to_pay_date,
        days_overdue=days_over,
    )


def serialize_suggestion(sugg: Suggestion, inv_map: dict[int, InvoiceOut]) -> SuggestionOut:
    inv_ids: list[int] = json.loads(sugg.invoice_ids_json)
    reasons_raw: list[dict] = json.loads(sugg.reasons_json)
    return SuggestionOut(
        id=sugg.id,
        txn_id=sugg.txn_id,
        invoice_ids=inv_ids,
        invoices=[inv_map[iid] for iid in inv_ids if iid in inv_map],
        matched_total_paise=sugg.matched_total_paise,
        payment_currency=sugg.payment_currency,
        fx_rate_used=sugg.fx_rate_used,
        fx_rate_date=sugg.fx_rate_date,
        fx_source=sugg.fx_source,
        variance_paise=sugg.variance_paise,
        variance_type=sugg.variance_type,
        variance_reason=sugg.variance_reason,
        confidence=sugg.confidence,
        rule_confidence=sugg.rule_confidence,
        learned_confidence=sugg.learned_confidence,
        drift_detected=bool(sugg.drift_detected),
        routing=sugg.routing,
        reasons=[ReasonOut(**r) for r in reasons_raw],
        status=sugg.status,
        was_overridden=bool(sugg.was_overridden),
    )


def build_invoice_out_map(db: Session) -> dict[int, InvoiceOut]:
    rows = db.query(Invoice, Customer.name).join(Customer, Invoice.customer_id == Customer.id).all()
    return {inv.id: serialize_invoice(inv, cname) for inv, cname in rows}


def serialize_txn(
    txn: BankTxn, suggs: list[Suggestion], inv_map: dict[int, InvoiceOut]
) -> BankTxnOut:
    sugg_outs = [serialize_suggestion(s, inv_map) for s in suggs]
    best = next((s for s in sugg_outs if s.status == "approved"), None)
    if best is None:
        best = next((s for s in sugg_outs if s.status == "pending"), None)
    if best is None and sugg_outs:
        best = sugg_outs[0]
    return BankTxnOut(
        id=txn.id,
        external_ref=txn.external_ref,
        amount_paise=txn.amount_paise,
        currency=txn.currency,
        payer_name=txn.payer_name,
        payer_account=txn.payer_account,
        note=txn.note,
        txn_date=txn.txn_date,
        status=txn.status,
        best_suggestion=best,
        suggestions=sugg_outs,
    )
