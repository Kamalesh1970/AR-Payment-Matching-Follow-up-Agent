import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ConflictError, NotFoundError
from app.models import BankTxn, Customer, Invoice, Suggestion
from app.services.audit import record_audit
from app.services.candidates import identify_customer, select_candidates
from app.services.extractor import get_extractor
from app.services.scoring import score_subsets
from app.services.solver import find_candidate_subsets


def run_match_for_txn(
    db: Session, txn_id: int, settings: Settings, actor: str = "finance_user"
) -> list[Suggestion]:
    txn = db.query(BankTxn).filter(BankTxn.id == txn_id).first()
    if txn is None:
        raise NotFoundError("BankTxn", txn_id)
    if txn.status == "approved":
        raise ConflictError("ALREADY_APPROVED", "Transaction is already approved")

    # Clear prior pending/stale suggestions before regenerating
    db.query(Suggestion).filter(
        Suggestion.txn_id == txn_id, Suggestion.status.in_(["pending", "stale"])
    ).delete(synchronize_session=False)

    now_iso = datetime.now(UTC).isoformat(timespec="seconds")

    if txn.amount_paise <= 0:
        txn.status = "unapplied"
        txn.matched_at = now_iso
        record_audit(
            db,
            action="RUN_MATCH",
            entity_type="bank_txn",
            entity_id=txn.id,
            after={"status": "unapplied", "reason": "Non-positive amount (refund/reversal)"},
            actor=actor,
        )
        db.commit()
        return []

    customers = db.query(Customer).all()
    all_invoices = db.query(Invoice).all()
    open_invoices = [inv for inv in all_invoices if inv.status in ("open", "partial")]
    all_invoice_nos = {inv.invoice_no.upper() for inv in all_invoices}

    extractor = get_extractor(settings)
    extraction = extractor.extract(txn.note, all_invoice_nos)

    customer_match = identify_customer(txn.payer_name, txn.payer_account, customers, settings)
    candidates, widened, cap_hit = select_candidates(customer_match, open_invoices, settings)
    subsets = find_candidate_subsets(candidates, txn.amount_paise, settings, cap_hit)
    scored = score_subsets(
        subsets=subsets,
        payment_paise=txn.amount_paise,
        txn_date=txn.txn_date,
        extracted_refs=extraction.invoice_refs,
        all_invoice_nos=all_invoice_nos,
        customer_match=customer_match,
        widened_to_all=widened,
        settings=settings,
    )

    created: list[Suggestion] = []
    for item in scored:
        inv_ids = [inv.id for inv in item.subset.invoices]
        snapshot = {
            str(inv.id): {
                "version": inv.version,
                "paid_paise": inv.paid_paise,
                "status": inv.status,
            }
            for inv in item.subset.invoices
        }
        reasons_payload = [
            {
                "signal": r.signal,
                "value": r.value,
                "contribution": r.contribution,
                "detail": r.detail,
            }
            for r in item.reasons
        ]
        sugg = Suggestion(
            txn_id=txn.id,
            invoice_ids_json=json.dumps(inv_ids),
            invoice_snapshot_json=json.dumps(snapshot),
            matched_total_paise=item.subset.matched_total_paise,
            variance_paise=item.variance.variance_paise,
            variance_type=item.variance.variance_type,
            variance_reason=item.variance.reason,
            confidence=item.confidence,
            routing=item.routing,
            reasons_json=json.dumps(reasons_payload),
            status="pending",
        )
        db.add(sugg)
        created.append(sugg)

    if not created or created[0].routing == "UNCLEAR":
        txn.status = "unapplied"
    else:
        txn.status = "suggested"
    txn.matched_at = now_iso

    db.flush()
    record_audit(
        db,
        action="RUN_MATCH",
        entity_type="bank_txn",
        entity_id=txn.id,
        after={
            "status": txn.status,
            "suggestions_count": len(created),
            "top_confidence": created[0].confidence if created else None,
        },
        actor=actor,
    )
    db.commit()
    return created


def run_match_all(
    db: Session, settings: Settings, actor: str = "finance_user"
) -> dict[str, int]:
    txns = (
        db.query(BankTxn)
        .filter(BankTxn.status.in_(["unmatched", "suggested", "unapplied"]))
        .order_by(BankTxn.id.asc())
        .all()
    )
    matched = 0
    for txn in txns:
        suggs = run_match_for_txn(db, txn.id, settings, actor=actor)
        if suggs:
            matched += 1
    return {"processed": len(txns), "matched": matched}
