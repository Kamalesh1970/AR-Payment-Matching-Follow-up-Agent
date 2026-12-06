from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import NotFoundError
from app.models import ErpOutbox, Invoice, SyncState, User
from app.services.erp import get_erp_connector
from app.services.erp_sync import push_outbox_item, sync_inbound_from_erp

router = APIRouter(prefix="/erp", tags=["erp"])


@router.get("/status", response_model=dict)
def erp_status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    connector = get_erp_connector(settings)
    state = db.query(SyncState).filter(SyncState.connector == connector.name).first()
    pending = db.query(ErpOutbox).filter(ErpOutbox.status == "pending").count()
    failed = db.query(ErpOutbox).filter(ErpOutbox.status == "failed").count()
    acked = db.query(ErpOutbox).filter(ErpOutbox.status == "acknowledged").count()
    return {
        "health": connector.health_check(),
        "sync_state": {
            "cursor": state.cursor if state else None,
            "last_success_at": (
                state.last_success_at.isoformat() if state and state.last_success_at else None
            ),
            "last_error": state.last_error if state else None,
            "consecutive_failures": state.consecutive_failures if state else 0,
            "circuit_open_until": (
                state.circuit_open_until.isoformat() if state and state.circuit_open_until else None
            ),
        },
        "outbox_counts": {"pending": pending, "failed": failed, "acknowledged": acked},
    }


@router.get("/outbox", response_model=list[dict])
def list_outbox(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[dict]:
    rows = (
        db.query(ErpOutbox, Invoice.invoice_no)
        .join(Invoice, ErpOutbox.invoice_id == Invoice.id)
        .order_by(ErpOutbox.id.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": o.id,
            "allocation_id": o.allocation_id,
            "txn_id": o.txn_id,
            "invoice_id": o.invoice_id,
            "invoice_no": inv_no,
            "connector": o.connector,
            "idempotency_key": o.idempotency_key,
            "status": o.status,
            "retry_count": o.retry_count,
            "external_reference": o.external_reference,
            "last_error": o.last_error,
            "created_at": o.created_at.isoformat(),
        }
        for o, inv_no in rows
    ]


@router.get("/outbox/{outbox_id}/tally-xml")
def get_tally_xml(
    outbox_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> Response:
    item = db.query(ErpOutbox).filter(ErpOutbox.id == outbox_id).first()
    if item is None:
        raise NotFoundError("ErpOutbox", outbox_id)
    return Response(content=item.voucher_xml or "", media_type="application/xml")


@router.post("/outbox/{outbox_id}/retry", response_model=dict)
def retry_outbox(
    outbox_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("APPROVER", "ADMIN")),
) -> dict:
    connector = get_erp_connector(settings)
    item = push_outbox_item(db, outbox_id, connector, settings, actor=actor_label(user))
    return {
        "id": item.id,
        "status": item.status,
        "external_reference": item.external_reference,
        "last_error": item.last_error,
    }


@router.post("/sync-inbound", response_model=dict)
def sync_inbound(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    connector = get_erp_connector(settings)
    return sync_inbound_from_erp(db, connector, settings, actor=actor_label(user))
