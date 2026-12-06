from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.api.serializers import build_invoice_out_map, serialize_suggestion, serialize_txn
from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import NotFoundError
from app.models import BankTxn, Suggestion, User
from app.schemas.common import BankTxnOut, SuggestionOut
from app.services.matching import run_match_all, run_match_for_txn

router = APIRouter(tags=["transactions"])


@router.get("/transactions", response_model=dict)
def list_transactions(
    status: str | None = Query(default=None, description="Filter by transaction status"),
    currency: str | None = Query(default=None, description="Filter by ISO 4217 currency"),
    q: str | None = Query(default=None, description="Search payer name, note, or external_ref"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    query = db.query(BankTxn)
    if status:
        query = query.filter(BankTxn.status == status)
    if currency:
        query = query.filter(BankTxn.currency == currency.strip().upper())
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                BankTxn.payer_name.ilike(like),
                BankTxn.note.ilike(like),
                BankTxn.external_ref.ilike(like),
            )
        )

    total = query.count()
    txns = query.order_by(BankTxn.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    inv_map = build_invoice_out_map(db)
    txn_ids = [t.id for t in txns]
    sugg_map: dict[int, list[Suggestion]] = {}
    if txn_ids:
        suggs = (
            db.query(Suggestion)
            .filter(Suggestion.txn_id.in_(txn_ids))
            .order_by(Suggestion.confidence.desc(), Suggestion.id.asc())
            .all()
        )
        for s in suggs:
            sugg_map.setdefault(s.txn_id, []).append(s)

    items = [
        serialize_txn(t, sugg_map.get(t.id, []), inv_map).model_dump(mode="json") for t in txns
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/transactions/{txn_id}", response_model=BankTxnOut)
def get_transaction(
    txn_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> BankTxnOut:
    txn = db.query(BankTxn).filter(BankTxn.id == txn_id).first()
    if txn is None:
        raise NotFoundError("BankTxn", txn_id)
    inv_map = build_invoice_out_map(db)
    suggs = (
        db.query(Suggestion)
        .filter(Suggestion.txn_id == txn.id)
        .order_by(Suggestion.confidence.desc(), Suggestion.id.asc())
        .all()
    )
    return serialize_txn(txn, suggs, inv_map)


@router.post("/transactions/{txn_id}/match", response_model=list[SuggestionOut])
def match_transaction_endpoint(
    txn_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> list[SuggestionOut]:
    suggs = run_match_for_txn(db, txn_id, settings, actor=actor_label(user))
    inv_map = build_invoice_out_map(db)
    return [serialize_suggestion(s, inv_map) for s in suggs]


@router.post("/match-all", response_model=dict)
def match_all_endpoint(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_roles("ANALYST", "APPROVER", "ADMIN")),
) -> dict[str, int]:
    return run_match_all(db, settings, actor=actor_label(user))
