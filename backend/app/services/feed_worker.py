import hashlib
import hmac
import json
import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import NotFoundError, UnauthorizedError, ValidationDomainError
from app.models import Allocation, BankTxn, FeedEvent, Invoice, Suggestion
from app.seed.data import compute_dedupe_hash
from app.services.audit import record_audit
from app.services.feeds import get_feed_provider
from app.services.matching import run_match_for_txn


def compute_webhook_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    msg = f"{timestamp}.".encode() + raw_body
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_webhook_headers(
    secret: str,
    signature: str,
    timestamp_str: str,
    raw_body: bytes,
    tolerance_sec: int,
    now_epoch: int | None = None,
) -> int:
    if not signature or not timestamp_str:
        raise UnauthorizedError("MISSING_SIGNATURE", "Missing webhook signature or timestamp")
    try:
        ts = int(timestamp_str)
    except ValueError as exc:
        raise ValidationDomainError("Invalid webhook timestamp") from exc

    now = now_epoch if now_epoch is not None else int(time.time())
    if abs(now - ts) > tolerance_sec:
        raise UnauthorizedError("REPLAY_REJECTED", "Webhook timestamp outside allowed tolerance")

    expected = compute_webhook_signature(secret, timestamp_str, raw_body)
    provided = signature.removeprefix("sha256=").strip()
    if not hmac.compare_digest(expected, provided):
        raise UnauthorizedError("INVALID_SIGNATURE", "Invalid webhook HMAC signature")
    return ts


def receive_feed_event(
    db: Session,
    provider_id: str,
    idempotency_key: str,
    event_timestamp: int,
    raw_body: bytes,
    settings: Settings,
) -> tuple[FeedEvent, bool]:
    get_feed_provider(provider_id)
    if len(raw_body) > settings.bank_feed_max_payload_bytes:
        raise ValidationDomainError("Webhook payload exceeds maximum allowed size")
    if not idempotency_key.strip():
        raise ValidationDomainError("X-Idempotency-Key header is required")

    try:
        json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationDomainError("Webhook body must be valid UTF-8 JSON") from exc

    existing = (
        db.query(FeedEvent)
        .filter(
            FeedEvent.provider_id == provider_id,
            FeedEvent.idempotency_key == idempotency_key,
        )
        .first()
    )
    if existing is not None:
        return existing, True

    ev = FeedEvent(
        provider_id=provider_id,
        idempotency_key=idempotency_key,
        event_timestamp=event_timestamp,
        payload_json=raw_body.decode("utf-8"),
        status="received",
    )
    db.add(ev)
    db.flush()
    record_audit(
        db,
        action="FEED_EVENT_RECEIVED",
        entity_type="feed_event",
        entity_id=ev.id,
        after={"provider_id": provider_id, "idempotency_key": idempotency_key},
        actor=f"feed:{provider_id}",
    )
    db.commit()
    return ev, False


def _handle_reversal(db: Session, parsed_rev, actor: str) -> BankTxn:
    parent = None
    if parsed_rev.reversed_external_ref:
        parent = (
            db.query(BankTxn)
            .filter(BankTxn.external_ref == parsed_rev.reversed_external_ref)
            .first()
        )

    d_hash = compute_dedupe_hash(
        parsed_rev.amount_minor, parsed_rev.txn_date, parsed_rev.payer_name, parsed_rev.note
    )
    rev_txn = BankTxn(
        external_ref=parsed_rev.external_ref,
        dedupe_hash=d_hash,
        amount_paise=parsed_rev.amount_minor,
        currency=parsed_rev.currency,
        payer_name=parsed_rev.payer_name,
        payer_account=parsed_rev.payer_account,
        note=parsed_rev.note,
        txn_date=parsed_rev.txn_date,
        status="unapplied",
        parent_txn_id=parent.id if parent else None,
    )
    db.add(rev_txn)
    db.flush()

    if parent is not None:
        # Re-open allocations on the original transaction for human review without deleting history
        allocs = db.query(Allocation).filter(Allocation.txn_id == parent.id).all()
        for alloc in allocs:
            inv = db.query(Invoice).filter(Invoice.id == alloc.invoice_id).first()
            if inv is not None:
                inv.paid_paise = max(0, inv.paid_paise - alloc.allocated_paise)
                inv.status = "partial" if inv.paid_paise > 0 else "open"
                inv.version += 1
        parent.status = "unapplied"
        record_audit(
            db,
            action="REVERSAL_REOPENED",
            entity_type="bank_txn",
            entity_id=parent.id,
            after={"reversal_txn_id": rev_txn.id, "reopened_allocations": len(allocs)},
            actor=actor,
        )
    return rev_txn


def process_feed_event(db: Session, event_id: int, settings: Settings) -> FeedEvent:
    ev = db.query(FeedEvent).filter(FeedEvent.id == event_id).first()
    if ev is None:
        raise NotFoundError("FeedEvent", event_id)
    if ev.status == "processed":
        return ev

    actor = f"feed:{ev.provider_id}"
    try:
        provider = get_feed_provider(ev.provider_id)
        payload = json.loads(ev.payload_json)
        parsed = provider.parse(payload)

        if not parsed.txns and parsed.errors:
            raise ValidationDomainError(f"All events in batch failed: {parsed.errors[0]['error']}")

        existing_refs = {
            r[0]
            for r in db.query(BankTxn.external_ref).filter(BankTxn.external_ref.isnot(None)).all()
        }
        existing_hashes = {r[0] for r in db.query(BankTxn.dedupe_hash).all()}

        inserted_ids: list[int] = []
        duplicates = 0

        for item in parsed.txns:
            d_hash = compute_dedupe_hash(
                item.amount_minor, item.txn_date, item.payer_name, item.note
            )
            if item.external_ref in existing_refs or d_hash in existing_hashes:
                duplicates += 1
                continue

            if item.is_reversal:
                rev = _handle_reversal(db, item, actor)
                inserted_ids.append(rev.id)
                existing_refs.add(item.external_ref)
                existing_hashes.add(d_hash)
                continue

            txn = BankTxn(
                external_ref=item.external_ref,
                dedupe_hash=d_hash,
                amount_paise=item.amount_minor,
                currency=item.currency,
                payer_name=item.payer_name,
                payer_account=item.payer_account,
                note=item.note,
                txn_date=item.txn_date,
                status="unmatched",
            )
            db.add(txn)
            db.flush()
            existing_refs.add(item.external_ref)
            existing_hashes.add(d_hash)
            inserted_ids.append(txn.id)

        db.commit()

        # Auto-run matching for new positive credits (never auto-approves)
        matched_count = 0
        for tid in inserted_ids:
            txn_obj = db.query(BankTxn).filter(BankTxn.id == tid).first()
            if txn_obj and txn_obj.amount_paise > 0:
                suggs: list[Suggestion] = run_match_for_txn(db, tid, settings, actor=actor)
                if suggs:
                    matched_count += 1

        ev.status = "processed"
        ev.error_message = None
        ev.processed_at = datetime.now(UTC)
        ev.result_summary_json = json.dumps(
            {
                "inserted": len(inserted_ids),
                "duplicates": duplicates,
                "matched": matched_count,
                "row_errors": parsed.errors,
            }
        )
        record_audit(
            db,
            action="FEED_EVENT_PROCESSED",
            entity_type="feed_event",
            entity_id=ev.id,
            after=json.loads(ev.result_summary_json),
            actor=actor,
        )
        db.commit()
        return ev

    except Exception as exc:
        db.rollback()
        ev = db.query(FeedEvent).filter(FeedEvent.id == event_id).first()
        if ev is not None:
            ev.retry_count += 1
            ev.error_message = str(exc)
            ev.status = (
                "dead_letter"
                if ev.retry_count >= settings.bank_feed_max_retries
                or isinstance(exc, ValidationDomainError)
                else "failed"
            )
            record_audit(
                db,
                action="FEED_EVENT_FAILED",
                entity_type="feed_event",
                entity_id=ev.id,
                after={"status": ev.status, "retry_count": ev.retry_count, "error": str(exc)},
                actor=actor,
            )
            db.commit()
        return ev  # type: ignore[return-value]

