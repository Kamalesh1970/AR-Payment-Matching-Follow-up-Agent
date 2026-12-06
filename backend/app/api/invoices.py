import json
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.serializers import serialize_invoice
from app.db import get_db
from app.exceptions import NotFoundError
from app.models import Customer, Invoice, User
from app.schemas.common import InvoiceOut

router = APIRouter(tags=["invoices"])


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    status: str | None = Query(default=None),
    overdue: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> list[InvoiceOut]:
    query = db.query(Invoice, Customer.name).join(Customer, Invoice.customer_id == Customer.id)
    if status:
        query = query.filter(Invoice.status == status)
    rows = query.order_by(Invoice.due_date.asc(), Invoice.id.asc()).all()
    today = date.today()
    items = [serialize_invoice(inv, cname, today) for inv, cname in rows]
    if overdue is True:
        items = [i for i in items if i.days_overdue > 0]
    elif overdue is False:
        items = [i for i in items if i.days_overdue == 0]
    return items


@router.get("/customers/{customer_id}", response_model=dict)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    cust = db.query(Customer).filter(Customer.id == customer_id).first()
    if cust is None:
        raise NotFoundError("Customer", customer_id)
    invs = (
        db.query(Invoice)
        .filter(Invoice.customer_id == cust.id)
        .order_by(Invoice.due_date.asc())
        .all()
    )
    return {
        "id": cust.id,
        "name": cust.name,
        "email": cust.email,
        "aliases": json.loads(cust.aliases_json),
        "bank_accounts": json.loads(cust.bank_accounts_json),
        "credit_balance_paise": cust.credit_balance_paise,
        "invoices": [serialize_invoice(inv, cust.name).model_dump(mode="json") for inv in invs],
    }
