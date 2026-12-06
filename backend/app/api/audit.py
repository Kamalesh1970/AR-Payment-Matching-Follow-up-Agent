import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.models import AuditEvent, BankTxn, Invoice, Suggestion, User
from app.services.currency import convert_minor_amount
from app.services.fx import ManualRateProvider

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=dict)
def get_audit_log(
    entity: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    query = db.query(AuditEvent)
    if entity:
        query = query.filter(AuditEvent.entity_type == entity)
    total = query.count()
    events = (
        query.order_by(AuditEvent.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    )
    return {
        "items": [
            {
                "id": e.id,
                "actor": e.actor,
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "before": json.loads(e.before_json),
                "after": json.loads(e.after_json),
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/metrics", response_model=dict)
def get_metrics(
    reporting_currency: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    today = date.today()
    rep_cur = (reporting_currency or settings.reporting_currency).strip().upper()
    rate_provider = ManualRateProvider(db, settings)
    includes_converted = False

    def _to_reporting(amt: int, cur: str) -> int:
        nonlocal includes_converted
        if cur.upper() == rep_cur:
            return amt
        quote = rate_provider.get_rate(cur, rep_cur, today)
        if quote is None:
            return amt
        includes_converted = True
        return convert_minor_amount(amt, cur, rep_cur, quote.rate)

    open_invs = db.query(Invoice).filter(Invoice.status.in_(["open", "partial"])).all()
    open_receivables_paise = sum(_to_reporting(i.outstanding_paise, i.currency) for i in open_invs)
    overdue_paise = sum(
        _to_reporting(i.outstanding_paise, i.currency)
        for i in open_invs
        if (today - i.due_date).days > 0
    )

    buckets = {"0-7": 0, "8-21": 0, "22+": 0}
    for inv in open_invs:
        days = (today - inv.due_date).days
        if days <= 0:
            continue
        val = _to_reporting(inv.outstanding_paise, inv.currency)
        if days <= 7:
            buckets["0-7"] += val
        elif days <= 21:
            buckets["8-21"] += val
        else:
            buckets["22+"] += val

    txns = db.query(BankTxn).all()
    total_txns = len(txns)
    suggested_or_approved = sum(1 for t in txns if t.status in ("suggested", "approved"))
    approved_txns = [t for t in txns if t.status == "approved"]
    approved_suggs = db.query(Suggestion).filter(Suggestion.status == "approved").all()
    overridden_count = sum(1 for s in approved_suggs if s.was_overridden)

    # Average time to apply in seconds (between matched_at and approved_at)
    durations: list[float] = []
    for t in approved_txns:
        if t.matched_at and t.approved_at:
            try:
                t1 = datetime.fromisoformat(t.matched_at)
                t2 = datetime.fromisoformat(t.approved_at)
                durations.append(max(0.0, (t2 - t1).total_seconds()))
            except ValueError:
                pass

    routing_dist = {"HIGH": 0, "REVIEW": 0, "UNCLEAR": 0}
    for t in txns:
        best = (
            db.query(Suggestion)
            .filter(Suggestion.txn_id == t.id)
            .order_by(Suggestion.confidence.desc())
            .first()
        )
        if best and best.routing in routing_dist:
            routing_dist[best.routing] += 1

    return {
        "reporting_currency": rep_cur,
        "includes_converted_amounts": includes_converted,
        "open_receivables_paise": open_receivables_paise,
        "overdue_paise": overdue_paise,
        "unmatched_count": sum(1 for t in txns if t.status in ("unmatched", "unapplied")),
        "total_txns": total_txns,
        "auto_suggest_rate": round(suggested_or_approved / total_txns, 4) if total_txns else 0.0,
        "approval_rate": round(len(approved_txns) / total_txns, 4) if total_txns else 0.0,
        "override_rate": (
            round(overridden_count / len(approved_suggs), 4) if approved_suggs else 0.0
        ),
        "avg_time_to_apply_sec": round(sum(durations) / len(durations), 2) if durations else 0.0,
        "ageing_buckets_paise": buckets,
        "confidence_distribution": routing_dist,
    }
