from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.models import User
from app.schemas.common import ApproveRequest
from app.services.allocation import (
    approve_suggestion,
    reject_suggestion,
    submit_edited_allocation,
)

router = APIRouter(tags=["suggestions"])


@router.post("/suggestions/{suggestion_id}/edit", response_model=dict)
def edit_suggestion_endpoint(
    suggestion_id: int,
    body: ApproveRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    return submit_edited_allocation(
        db=db,
        suggestion_id=suggestion_id,
        invoice_ids=body.invoice_ids or [],
        acknowledge_variance=body.acknowledge_variance,
        user=user,
        settings=settings,
    )


@router.post("/suggestions/{suggestion_id}/approve", response_model=dict)
def approve_suggestion_endpoint(
    suggestion_id: int,
    body: ApproveRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    return approve_suggestion(
        db=db,
        suggestion_id=suggestion_id,
        settings=settings,
        invoice_ids_override=body.invoice_ids if body else None,
        acknowledge_variance=body.acknowledge_variance if body else False,
        actor=actor_label(user),
        actor_user=user,
    )


@router.post("/suggestions/{suggestion_id}/reject", response_model=dict)
def reject_suggestion_endpoint(
    suggestion_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    return reject_suggestion(db=db, suggestion_id=suggestion_id, actor=actor_label(user))
