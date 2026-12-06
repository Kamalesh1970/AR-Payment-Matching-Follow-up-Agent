from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.schemas.common import ApproveRequest
from app.services.allocation import approve_suggestion, reject_suggestion

router = APIRouter(tags=["suggestions"])


@router.post("/suggestions/{suggestion_id}/approve", response_model=dict)
def approve_suggestion_endpoint(
    suggestion_id: int,
    body: ApproveRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return approve_suggestion(
        db=db,
        suggestion_id=suggestion_id,
        settings=settings,
        invoice_ids_override=body.invoice_ids if body else None,
        acknowledge_variance=body.acknowledge_variance if body else False,
    )


@router.post("/suggestions/{suggestion_id}/reject", response_model=dict)
def reject_suggestion_endpoint(
    suggestion_id: int,
    db: Session = Depends(get_db),
) -> dict:
    return reject_suggestion(db=db, suggestion_id=suggestion_id)

