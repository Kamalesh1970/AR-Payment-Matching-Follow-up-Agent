from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.models import User
from app.schemas.common import SnoozeRequest
from app.services.followup import (
    generate_followup_draft,
    list_overdue_grouped,
    snooze_invoice_followup,
)

router = APIRouter(tags=["followups"])


@router.get("/followups/overdue", response_model=list[dict])
def get_overdue_followups(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[dict]:
    return list_overdue_grouped(db, settings)


@router.post("/followups/{invoice_id}/draft", response_model=dict)
def draft_followup_endpoint(
    invoice_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    return generate_followup_draft(db, invoice_id, settings, actor=actor_label(user))


@router.post("/followups/{invoice_id}/snooze", response_model=dict)
def snooze_followup_endpoint(
    invoice_id: int,
    body: SnoozeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    return snooze_invoice_followup(
        db, invoice_id, body.promise_to_pay_date, actor=actor_label(user)
    )
