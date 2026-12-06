import json
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ConflictError, NotFoundError
from app.models import (
    Allocation,
    BankTxn,
    Customer,
    ErpOutbox,
    Invoice,
    Suggestion,
    SyncState,
)
from app.services.audit import record_audit
from app.services.erp.base import ErpConnector, ErpReceiptPayload
from app.services.erp.tally_xml import generate_tally_receipt_xml
from app.services.matching import run_match_for_txn


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _get_or_create_sync_state(db: Session, connector_name: str) -> SyncState:
    state = db.query(SyncState).filter(SyncState.connector == connector_name).first()
    if state is None:
        state = SyncState(connector=connector_name)
        db.add(state)
        db.flush()
    return state


def enqueue_outbox_for_allocation(
    db: Session,
    allocation: Allocation,
    invoice: Invoice,
    txn: BankTxn,
    customer_name: str,
    connector_name: str = "local_file",
) -> ErpOutbox:
    existing = db.query(ErpOutbox).filter(ErpOutbox.allocation_id == allocation.id).first()
    if existing is not None:
        return existing

    xml = generate_tally_receipt_xml(
        invoice_no=invoice.invoice_no,
        customer_name=customer_name,
        amount_minor=allocation.allocated_paise,
        currency=allocation.currency,
        txn_date=txn.txn_date,
        narration=f"{txn.external_ref or ''} {txn.note}".strip(),
    )
    item = ErpOutbox(
        allocation_id=allocation.id,
        txn_id=txn.id,
        invoice_id=invoice.id,
        connector=connector_name,
        idempotency_key=f"alloc-{allocation.id}",
        status="pending",
        voucher_xml=xml,
    )
    db.add(item)
    db.flush()
    return item


def push_outbox_item(
    db: Session,
    outbox_id: int,
    connector: ErpConnector,
    settings: Settings,
    actor: str = "system",
) -> ErpOutbox:
    item = db.query(ErpOutbox).filter(ErpOutbox.id == outbox_id).first()
    if item is None:
        raise NotFoundError("ErpOutbox", outbox_id)
    if item.status == "acknowledged":
        return item

    state = _get_or_create_sync_state(db, connector.name)
    now = _now_utc()
    open_until = _as_utc(state.circuit_open_until)
    if open_until and open_until > now:
        item.status = "failed"
        item.last_error = f"Circuit open until {open_until.isoformat()}"
        item.updated_at = now
        db.commit()
        raise ConflictError("ERP_CIRCUIT_OPEN", item.last_error)

    inv = db.query(Invoice).filter(Invoice.id == item.invoice_id).first()
    txn = db.query(BankTxn).filter(BankTxn.id == item.txn_id).first()
    alloc = db.query(Allocation).filter(Allocation.id == item.allocation_id).first()
    cust = db.query(Customer).filter(Customer.id == inv.customer_id).first() if inv else None

    if inv is None or txn is None or alloc is None:
        raise NotFoundError("Allocation", item.allocation_id)

    receipt = ErpReceiptPayload(
        idempotency_key=item.idempotency_key,
        allocation_id=alloc.id,
        invoice_no=inv.invoice_no,
        customer_name=cust.name if cust else "Customer",
        amount_minor=alloc.allocated_paise,
        currency=alloc.currency,
        txn_date=txn.txn_date,
        external_ref=txn.external_ref,
        voucher_xml=item.voucher_xml or "",
    )

    try:
        ext_ref = connector.post_receipt(receipt)
        item.status = "acknowledged"
        item.external_reference = ext_ref
        item.last_error = None
        item.updated_at = now
        state.consecutive_failures = 0
        state.last_error = None
        state.last_success_at = now
        state.circuit_open_until = None
        record_audit(
            db,
            action="ERP_PUSH_SUCCESS",
            entity_type="erp_outbox",
            entity_id=item.id,
            after={"external_reference": ext_ref, "invoice_no": inv.invoice_no},
            actor=actor,
        )
        db.commit()
        return item
    except Exception as exc:
        item.status = "failed"
        item.retry_count += 1
        item.last_error = str(exc)
        item.next_retry_at = now + timedelta(seconds=min(300, 10 * (2**item.retry_count)))
        item.updated_at = now

        state.consecutive_failures += 1
        state.last_error = str(exc)
        if state.consecutive_failures >= settings.erp_circuit_failure_threshold:
            state.circuit_open_until = now + timedelta(seconds=settings.erp_circuit_reset_seconds)

        record_audit(
            db,
            action="ERP_PUSH_FAILED",
            entity_type="erp_outbox",
            entity_id=item.id,
            after={"retry_count": item.retry_count, "error": str(exc)},
            actor=actor,
        )
        db.commit()
        return item


def sync_inbound_from_erp(
    db: Session,
    connector: ErpConnector,
    settings: Settings,
    actor: str = "system",
) -> dict:
    state = _get_or_create_sync_state(db, connector.name)
    now = _now_utc()

    customers = connector.fetch_customers()
    invoices = connector.fetch_open_invoices()

    cust_upserted = 0
    cust_by_ext: dict[str, Customer] = {
        c.external_id: c for c in db.query(Customer).filter(Customer.external_id.isnot(None)).all()
    }
    cust_by_name: dict[str, Customer] = {c.name.lower(): c for c in db.query(Customer).all()}

    for ec in customers:
        existing = cust_by_ext.get(ec.external_id) or cust_by_name.get(ec.name.lower())
        if existing is None:
            c = Customer(
                external_id=ec.external_id,
                name=ec.name,
                email=ec.email,
                usual_currency=ec.usual_currency,
                aliases_json="[]",
                bank_accounts_json="[]",
            )
            db.add(c)
            db.flush()
            cust_by_ext[ec.external_id] = c
            cust_by_name[ec.name.lower()] = c
        else:
            existing.external_id = ec.external_id
            existing.name = ec.name
            if ec.email:
                existing.email = ec.email
            cust_by_ext[ec.external_id] = existing
        cust_upserted += 1

    inv_upserted = 0
    conflicts = 0
    affected_txn_ids: set[int] = set()
    affected_inv_ids: set[int] = set()

    for ei in invoices:
        cust = cust_by_ext.get(ei.customer_external_id)
        if cust is None:
            continue
        existing_inv = (
            db.query(Invoice)
            .filter((Invoice.external_id == ei.external_id) | (Invoice.invoice_no == ei.invoice_no))
            .first()
        )
        if existing_inv is None:
            db.add(
                Invoice(
                    external_id=ei.external_id,
                    invoice_no=ei.invoice_no,
                    customer_id=cust.id,
                    amount_paise=ei.amount_minor,
                    paid_paise=ei.amount_minor if ei.status == "paid" else 0,
                    currency=ei.currency,
                    issue_date=ei.issue_date,
                    due_date=ei.due_date,
                    status=ei.status,
                )
            )
            inv_upserted += 1
        else:
            changed = (
                existing_inv.amount_paise != ei.amount_minor or existing_inv.status != ei.status
            )
            if changed:
                before = {
                    "amount_paise": existing_inv.amount_paise,
                    "status": existing_inv.status,
                }
                existing_inv.external_id = ei.external_id
                existing_inv.amount_paise = ei.amount_minor
                existing_inv.status = ei.status
                if ei.status == "paid":
                    existing_inv.paid_paise = ei.amount_minor
                existing_inv.version += 1
                affected_inv_ids.add(existing_inv.id)
                conflicts += 1
                record_audit(
                    db,
                    action="ERP_INBOUND_CONFLICT",
                    entity_type="invoice",
                    entity_id=existing_inv.id,
                    before=before,
                    after={"amount_paise": ei.amount_minor, "status": ei.status},
                    actor=actor,
                )
            inv_upserted += 1

    db.flush()

    if affected_inv_ids:
        pending_suggs = db.query(Suggestion).filter(Suggestion.status == "pending").all()
        for sugg in pending_suggs:
            inv_ids = set(json.loads(sugg.invoice_ids_json))
            if inv_ids & affected_inv_ids:
                sugg.status = "stale"
                affected_txn_ids.add(sugg.txn_id)

    db.commit()

    for tid in sorted(affected_txn_ids):
        txn = db.query(BankTxn).filter(BankTxn.id == tid).first()
        if txn and txn.status != "approved":
            run_match_for_txn(db, tid, settings, actor=actor)

    state.last_success_at = now
    state.last_error = None
    state.consecutive_failures = 0
    state.cursor = now.isoformat(timespec="seconds")
    record_audit(
        db,
        action="ERP_INBOUND_SYNC",
        entity_type="sync_state",
        entity_id=connector.name,
        after={
            "customers": cust_upserted,
            "invoices": inv_upserted,
            "conflicts": conflicts,
            "rematched_txns": len(affected_txn_ids),
        },
        actor=actor,
    )
    db.commit()
    return {
        "customers_upserted": cust_upserted,
        "invoices_upserted": inv_upserted,
        "conflicts": conflicts,
        "rematched_txns": len(affected_txn_ids),
    }
