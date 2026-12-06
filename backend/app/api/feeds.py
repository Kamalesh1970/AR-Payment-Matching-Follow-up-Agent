import json

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import SessionLocal, get_db
from app.exceptions import NotFoundError
from app.models import FeedEvent, User
from app.services.audit import record_audit
from app.services.feed_worker import (
    process_feed_event,
    receive_feed_event,
    verify_webhook_headers,
)

router = APIRouter(prefix="/feeds", tags=["feeds"])


def _run_worker_task(event_id: int) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        process_feed_event(db, event_id, settings)


@router.post("/{provider_id}/webhook", status_code=status.HTTP_202_ACCEPTED, response_model=dict)
async def ingest_webhook(
    provider_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    x_remit_signature: str = Header(default=""),
    x_remit_timestamp: str = Header(default=""),
    x_idempotency_key: str = Header(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    raw_body = await request.body()
    ts = verify_webhook_headers(
        secret=settings.bank_feed_webhook_secret,
        signature=x_remit_signature,
        timestamp_str=x_remit_timestamp,
        raw_body=raw_body,
        tolerance_sec=settings.bank_feed_timestamp_tolerance_sec,
    )
    ev, is_duplicate = receive_feed_event(
        db=db,
        provider_id=provider_id,
        idempotency_key=x_idempotency_key,
        event_timestamp=ts,
        raw_body=raw_body,
        settings=settings,
    )
    if not is_duplicate:
        is_in_memory = getattr(getattr(db.get_bind(), "url", None), "database", None) in (
            None,
            "",
            ":memory:",
        )
        if is_in_memory:
            process_feed_event(db, ev.id, settings)
        else:
            background_tasks.add_task(_run_worker_task, ev.id)

    return {
        "event_id": ev.id,
        "provider_id": ev.provider_id,
        "status": ev.status,
        "duplicate": is_duplicate,
    }


@router.get("/events", response_model=list[dict])
def list_feed_events(
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[dict]:
    q = db.query(FeedEvent)
    if status_filter:
        q = q.filter(FeedEvent.status == status_filter)
    rows = q.order_by(FeedEvent.id.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "provider_id": r.provider_id,
            "idempotency_key": r.idempotency_key,
            "status": r.status,
            "retry_count": r.retry_count,
            "error_message": r.error_message,
            "result_summary": json.loads(r.result_summary_json or "{}"),
            "created_at": r.created_at.isoformat(),
            "processed_at": r.processed_at.isoformat() if r.processed_at else None,
        }
        for r in rows
    ]


@router.get("/events/{event_id}", response_model=dict)
def get_feed_event(
    event_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    r = db.query(FeedEvent).filter(FeedEvent.id == event_id).first()
    if r is None:
        raise NotFoundError("FeedEvent", event_id)
    return {
        "id": r.id,
        "provider_id": r.provider_id,
        "idempotency_key": r.idempotency_key,
        "event_timestamp": r.event_timestamp,
        "status": r.status,
        "retry_count": r.retry_count,
        "error_message": r.error_message,
        "payload": json.loads(r.payload_json),
        "result_summary": json.loads(r.result_summary_json or "{}"),
        "created_at": r.created_at.isoformat(),
        "processed_at": r.processed_at.isoformat() if r.processed_at else None,
    }


@router.get("/status", response_model=list[dict])
def feed_status_summary(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[dict]:
    rows = db.query(FeedEvent).order_by(FeedEvent.id.desc()).all()
    by_prov: dict[str, dict] = {}
    for r in rows:
        entry = by_prov.setdefault(
            r.provider_id,
            {
                "provider_id": r.provider_id,
                "last_event_at": r.created_at.isoformat(),
                "processed": 0,
                "failed": 0,
                "dead_letter": 0,
                "received": 0,
            },
        )
        if r.status in entry:
            entry[r.status] += 1
    return list(by_prov.values())


@router.post("/events/{event_id}/retry", response_model=dict)
def retry_feed_event(
    event_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    ev = db.query(FeedEvent).filter(FeedEvent.id == event_id).first()
    if ev is None:
        raise NotFoundError("FeedEvent", event_id)
    ev.status = "received"
    record_audit(
        db,
        action="FEED_EVENT_RETRY",
        entity_type="feed_event",
        entity_id=ev.id,
        actor=actor_label(user),
    )
    db.commit()
    updated = process_feed_event(db, ev.id, settings)
    return {"event_id": updated.id, "status": updated.status, "error": updated.error_message}
