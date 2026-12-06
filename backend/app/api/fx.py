from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.db import get_db
from app.models import FxRate, User
from app.services.fx import import_fx_rates_csv, upsert_fx_rate

router = APIRouter(prefix="/fx", tags=["fx"])


class FxRateCreate(BaseModel):
    base_currency: str = Field(..., examples=["USD"])
    quote_currency: str = Field(..., examples=["INR"])
    rate: Decimal = Field(..., examples=["84.50"])
    as_of_date: date = Field(..., examples=["2026-12-05"])
    source: str = "manual"


@router.get("/rates", response_model=list[dict])
def list_fx_rates(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[dict]:
    rows = db.query(FxRate).order_by(FxRate.as_of_date.desc(), FxRate.id.desc()).all()
    return [
        {
            "id": r.id,
            "base_currency": r.base_currency,
            "quote_currency": r.quote_currency,
            "rate": str(r.rate),
            "as_of_date": r.as_of_date.isoformat(),
            "source": r.source,
        }
        for r in rows
    ]


@router.post("/rates", response_model=dict)
def create_fx_rate(
    body: FxRateCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    r = upsert_fx_rate(
        db=db,
        base_currency=body.base_currency,
        quote_currency=body.quote_currency,
        rate=body.rate,
        as_of_date=body.as_of_date,
        source=body.source,
        actor=actor_label(user),
    )
    return {
        "id": r.id,
        "base_currency": r.base_currency,
        "quote_currency": r.quote_currency,
        "rate": str(r.rate),
        "as_of_date": r.as_of_date.isoformat(),
        "source": r.source,
    }


@router.post("/rates/import", response_model=dict)
async def import_fx_rates(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    raw = await file.read()
    return import_fx_rates_csv(db, raw, actor=actor_label(user))

