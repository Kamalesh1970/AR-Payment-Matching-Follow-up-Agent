from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.models import User
from app.services.ingestion import import_bank_statement_csv, import_invoices_csv

router = APIRouter(tags=["imports"])


@router.post("/imports/invoices", response_model=dict)
async def upload_invoices_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    raw = await file.read()
    return import_invoices_csv(db, raw, settings, actor=actor_label(user))


@router.post("/imports/bank-statement", response_model=dict)
async def upload_bank_statement_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    raw = await file.read()
    return import_bank_statement_csv(db, raw, settings, actor=actor_label(user))
