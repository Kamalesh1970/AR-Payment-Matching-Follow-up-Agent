import json
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationDomainError
from app.ml.features import FEATURE_VERSION, extract_feature_vector
from app.models import (
    Allocation,
    BankTxn,
    Customer,
    DecisionTrainingRow,
    Invoice,
    Suggestion,
    User,
)
from app.services.audit import record_audit
from app.services.currency import convert_minor_amount
from app.services.erp import get_erp_connector
from app.services.erp_sync import enqueue_outbox_for_allocation, push_outbox_item
from app.services.variance import classify_variance


def submit_edited_allocation(
    db: Session,
    suggestion_id: int,
    invoice_ids: list[int],
    acknowledge_variance: bool,
    user: User,
    settings: Settings,
) -> dict:
    sugg = db.query(Suggestion).filter(Suggestion.id == suggestion_id).first()
    if sugg is None:
        raise NotFoundError("Suggestion", suggestion_id)
    if sugg.status != "pending":
        raise ConflictError("SUGGESTION_NOT_PENDING", "Only pending suggestions can be edited")

    txn = db.query(BankTxn).filter(BankTxn.id == sugg.txn_id).first()
    if txn is None:
        raise NotFoundError("BankTxn", sugg.txn_id)
    if not invoice_ids:
        raise ValidationDomainError("At least one invoice must be selected")

    invoices = (
        db.query(Invoice)
        .filter(Invoice.id.in_(invoice_ids))
        .order_by(Invoice.due_date.asc(), Invoice.id.asc())
        .all()
    )
    if len(invoices) != len(set(invoice_ids)):
        raise NotFoundError("Invoice", invoice_ids)

    matched_total = sum(inv.outstanding_paise for inv in invoices)
    if matched_total != txn.amount_paise and not acknowledge_variance:
        raise ValidationDomainError(
            "Edited allocation total differs from payment amount; variance acknowledgement required",
            details={"matched_total_paise": matched_total, "payment_paise": txn.amount_paise},
        )

    before_ids = json.loads(sugg.invoice_ids_json)
    variance = classify_variance(txn.amount_paise, matched_total, settings)
    sugg.invoice_ids_json = json.dumps([inv.id for inv in invoices])
    sugg.matched_total_paise = matched_total
    sugg.variance_paise = variance.variance_paise
    sugg.variance_type = variance.variance_type
    sugg.variance_reason = variance.reason
    sugg.was_overridden = 1
    sugg.edited_by_user_id = user.id

    record_audit(
        db,
        action="EDIT_ALLOCATION",
        entity_type="suggestion",
        entity_id=sugg.id,
        before={"invoice_ids": before_ids},
        after={"invoice_ids": [inv.id for inv in invoices], "edited_by": user.id},
        actor=f"user:{user.id}:{user.email}",
    )
    db.commit()
    return {
        "status": "pending",
        "suggestion_id": sugg.id,
        "edited_by_user_id": user.id,
        "matched_total_paise": matched_total,
    }


def approve_suggestion(
    db: Session,
    suggestion_id: int,
    settings: Settings,
    invoice_ids_override: list[int] | None = None,
    acknowledge_variance: bool = False,
    actor: str = "finance_user",
    actor_user: User | None = None,
) -> dict:
    sugg = db.query(Suggestion).filter(Suggestion.id == suggestion_id).first()
    if sugg is None:
        raise NotFoundError("Suggestion", suggestion_id)

    txn = db.query(BankTxn).filter(BankTxn.id == sugg.txn_id).first()
    if txn is None:
        raise NotFoundError("BankTxn", sugg.txn_id)

    # Idempotent retry: already approved on this exact suggestion
    if sugg.status == "approved" and txn.status == "approved":
        existing_allocs = db.query(Allocation).filter(Allocation.txn_id == txn.id).all()
        return {
            "status": "approved",
            "idempotent_replay": True,
            "txn_id": txn.id,
            "suggestion_id": sugg.id,
            "allocated_invoices": [a.invoice_id for a in existing_allocs],
        }

    if txn.status == "approved":
        raise ConflictError(
            "TXN_ALREADY_APPROVED", "Transaction was already approved via another suggestion"
        )

    if sugg.status == "stale":
        raise ConflictError(
            "STALE_SUGGESTION", "Suggestion is stale; re-run matching before approving"
        )

    original_ids: list[int] = json.loads(sugg.invoice_ids_json)
    target_ids = invoice_ids_override if invoice_ids_override is not None else original_ids
    if not target_ids:
        raise ValidationDomainError("At least one invoice must be selected")

    invoices = (
        db.query(Invoice)
        .filter(Invoice.id.in_(target_ids))
        .order_by(Invoice.due_date.asc(), Invoice.id.asc())
        .all()
    )
    if len(invoices) != len(set(target_ids)):
        raise NotFoundError("Invoice", target_ids)

    # Stale check against snapshot
    snapshot: dict[str, dict] = json.loads(sugg.invoice_snapshot_json or "{}")
    for inv in invoices:
        snap = snapshot.get(str(inv.id))
        if snap is not None and (
            inv.version != snap["version"] or inv.paid_paise != snap["paid_paise"]
        ):
            sugg.status = "stale"
            db.commit()
            raise ConflictError(
                "STALE_SUGGESTION",
                f"Invoice {inv.invoice_no} changed since suggestion was generated. Re-run matching.",
                details={"invoice_no": inv.invoice_no},
            )
        if inv.status == "paid":
            raise ConflictError(
                "INVOICE_ALREADY_PAID",
                f"Invoice {inv.invoice_no} is already paid",
                details={"invoice_no": inv.invoice_no},
            )

    matched_total = sum(inv.outstanding_paise for inv in invoices)
    overridden = set(target_ids) != set(original_ids)
    if overridden and matched_total != txn.amount_paise and not acknowledge_variance:
        raise ValidationDomainError(
            "Edited allocation total differs from payment amount; variance acknowledgement required",
            details={"matched_total_paise": matched_total, "payment_paise": txn.amount_paise},
        )

    if actor_user is not None:
        if actor_user.role == "ANALYST" and txn.amount_paise > settings.analyst_approve_limit_paise:
            raise ForbiddenError(
                "APPROVAL_LIMIT_EXCEEDED",
                "Analysts cannot approve allocations above the configured limit; an Approver is required",
            )
        needs_checker = (
            txn.amount_paise > settings.maker_checker_threshold_paise
            or matched_total > settings.maker_checker_threshold_paise
        )
        if (
            needs_checker
            and sugg.edited_by_user_id is not None
            and sugg.edited_by_user_id == actor_user.id
        ):
            raise ForbiddenError(
                "MAKER_CHECKER_VIOLATION",
                "Allocations edited above the maker-checker threshold must be approved by a different user",
            )
        if needs_checker and overridden and sugg.edited_by_user_id is None:
            raise ForbiddenError(
                "MAKER_CHECKER_VIOLATION",
                "Submit edited allocation first; a different approver must approve above the threshold",
            )

    before_state = {
        "txn_status": txn.status,
        "invoices": {
            inv.invoice_no: {"paid_paise": inv.paid_paise, "status": inv.status} for inv in invoices
        },
    }

    # Allocate payment oldest-first (converting cross-currency when fx_rate_used is set)
    remaining = txn.amount_paise
    allocated_summary: list[dict] = []
    fx_rate_dec = Decimal(sugg.fx_rate_used) if sugg.fx_rate_used else None
    for inv in invoices:
        outstanding = inv.outstanding_paise
        if inv.currency.upper() == txn.currency.upper() or fx_rate_dec is None:
            alloc_amt = min(remaining, outstanding) if remaining > 0 else 0
            remaining -= alloc_amt
        else:
            outstanding_in_pay = convert_minor_amount(
                outstanding, inv.currency, txn.currency, fx_rate_dec
            )
            pay_used = min(remaining, outstanding_in_pay) if remaining > 0 else 0
            remaining -= pay_used
            alloc_amt = (
                outstanding
                if pay_used >= outstanding_in_pay
                else convert_minor_amount(
                    pay_used, txn.currency, inv.currency, Decimal("1") / fx_rate_dec
                )
            )
            alloc_amt = min(alloc_amt, outstanding)

        if alloc_amt > 0:
            inv.paid_paise += alloc_amt
        inv.status = (
            "paid"
            if inv.paid_paise >= inv.amount_paise
            else ("partial" if inv.paid_paise > 0 else "open")
        )
        inv.version += 1

        db.add(
            Allocation(
                txn_id=txn.id,
                invoice_id=inv.id,
                suggestion_id=sugg.id,
                allocated_paise=alloc_amt,
                currency=inv.currency,
                fx_rate_used=sugg.fx_rate_used,
                fx_rate_date=sugg.fx_rate_date,
                fx_source=sugg.fx_source,
            )
        )
        allocated_summary.append(
            {
                "invoice_id": inv.id,
                "invoice_no": inv.invoice_no,
                "allocated_paise": alloc_amt,
                "currency": inv.currency,
            }
        )

    # Excess payment stored as customer credit
    if remaining > 0 and invoices:
        cust = db.query(Customer).filter(Customer.id == invoices[0].customer_id).first()
        if cust is not None:
            cust.credit_balance_paise += remaining

    # Learn confirmed payer alias
    if invoices:
        cust = db.query(Customer).filter(Customer.id == invoices[0].customer_id).first()
        if cust is not None:
            aliases = json.loads(cust.aliases_json)
            existing_lower = {cust.name.lower(), *(a.lower() for a in aliases)}
            if txn.payer_name.strip().lower() not in existing_lower:
                aliases.append(txn.payer_name.strip())
                cust.aliases_json = json.dumps(aliases)

    variance = classify_variance(txn.amount_paise, matched_total, settings)
    sugg.invoice_ids_json = json.dumps([inv.id for inv in invoices])
    sugg.matched_total_paise = matched_total
    sugg.variance_paise = variance.variance_paise
    sugg.variance_type = variance.variance_type
    sugg.variance_reason = variance.reason
    sugg.was_overridden = 1 if overridden else 0
    sugg.status = "approved"

    # Reject sibling suggestions on this txn
    db.query(Suggestion).filter(
        Suggestion.txn_id == txn.id, Suggestion.id != sugg.id, Suggestion.status == "pending"
    ).update({"status": "rejected"}, synchronize_session=False)

    # Invalidate pending suggestions on other transactions that overlap these invoices
    other_pending = (
        db.query(Suggestion)
        .filter(Suggestion.txn_id != txn.id, Suggestion.status == "pending")
        .all()
    )
    allocated_set = {inv.id for inv in invoices}
    for other in other_pending:
        other_ids = set(json.loads(other.invoice_ids_json))
        if other_ids & allocated_set:
            other.status = "stale"

    txn.status = "approved"
    txn.approved_at = datetime.now(UTC).isoformat(timespec="seconds")

    after_state = {
        "txn_status": txn.status,
        "overridden": bool(overridden),
        "allocations": allocated_summary,
        "credit_added_paise": max(0, remaining),
    }
    record_audit(
        db,
        action="APPROVE_ALLOCATION",
        entity_type="suggestion",
        entity_id=sugg.id,
        before=before_state,
        after=after_state,
        actor=actor,
    )
    _record_training_decision(
        db,
        sugg=sugg,
        txn=txn,
        invoices=invoices,
        decision="approved_edited" if (overridden or sugg.was_overridden) else "approved_as_is",
    )
    db.commit()

    # Enqueue ERP outbox and attempt push (never rolls back human approval on failure)
    connector = get_erp_connector(settings)
    alloc_rows = db.query(Allocation).filter(Allocation.txn_id == txn.id).all()
    inv_lookup = {inv.id: inv for inv in invoices}
    cust_name = "Customer"
    if invoices:
        cust_obj = db.query(Customer).filter(Customer.id == invoices[0].customer_id).first()
        if cust_obj:
            cust_name = cust_obj.name
    for alloc in alloc_rows:
        inv_obj = inv_lookup.get(alloc.invoice_id)
        if inv_obj is not None:
            outbox_item = enqueue_outbox_for_allocation(
                db, alloc, inv_obj, txn, cust_name, connector_name=connector.name
            )
            db.commit()
            try:
                push_outbox_item(db, outbox_item.id, connector, settings, actor=actor)
            except Exception:
                pass

    return {
        "status": "approved",
        "idempotent_replay": False,
        "txn_id": txn.id,
        "suggestion_id": sugg.id,
        "allocated_invoices": [inv.id for inv in invoices],
        "credit_added_paise": max(0, remaining),
    }


def reject_suggestion(db: Session, suggestion_id: int, actor: str = "finance_user") -> dict:
    sugg = db.query(Suggestion).filter(Suggestion.id == suggestion_id).first()
    if sugg is None:
        raise NotFoundError("Suggestion", suggestion_id)
    if sugg.status == "approved":
        raise ConflictError("ALREADY_APPROVED", "Cannot reject an already approved suggestion")

    before_status = sugg.status
    sugg.status = "rejected"
    pending_left = (
        db.query(Suggestion)
        .filter(Suggestion.txn_id == sugg.txn_id, Suggestion.status == "pending")
        .count()
    )
    txn = db.query(BankTxn).filter(BankTxn.id == sugg.txn_id).first()
    if txn is not None and pending_left == 0 and txn.status != "approved":
        txn.status = "rejected"

    record_audit(
        db,
        action="REJECT_SUGGESTION",
        entity_type="suggestion",
        entity_id=sugg.id,
        before={"status": before_status},
        after={"status": "rejected"},
        actor=actor,
    )
    if txn is not None:
        inv_ids = json.loads(sugg.invoice_ids_json)
        invs = db.query(Invoice).filter(Invoice.id.in_(inv_ids)).all() if inv_ids else []
        _record_training_decision(db, sugg=sugg, txn=txn, invoices=invs, decision="rejected")
    db.commit()
    return {"status": "rejected", "suggestion_id": sugg.id, "txn_id": sugg.txn_id}


def _record_training_decision(
    db: Session,
    sugg: Suggestion,
    txn: BankTxn,
    invoices: list[Invoice],
    decision: str,
) -> None:
    reasons_list = json.loads(sugg.reasons_json or "[]")
    sig_vals = {r["signal"]: float(r.get("value", 0.0)) for r in reasons_list if "signal" in r}
    features = extract_feature_vector(
        signal_values=sig_vals,
        payment_minor=txn.amount_paise,
        matched_total_minor=sugg.matched_total_paise,
        invoices=invoices,
        candidate_count=len(invoices),
        payment_currency=txn.currency,
        cust_usual_currency=None,
        cust_prior_approvals=0,
    )
    db.add(
        DecisionTrainingRow(
            suggestion_id=sugg.id,
            txn_id=txn.id,
            decision=decision,
            label=1 if decision == "approved_as_is" else 0,
            is_synthetic=False,
            feature_version=FEATURE_VERSION,
            features_json=json.dumps(features),
            rule_confidence=(
                sugg.rule_confidence if sugg.rule_confidence is not None else sugg.confidence
            ),
        )
    )
