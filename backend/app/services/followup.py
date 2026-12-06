from datetime import date

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ConflictError, NotFoundError
from app.models import Customer, FollowupDraft, Invoice
from app.services.audit import record_audit


def format_paise_inr(amount_paise: int) -> str:
    neg = amount_paise < 0
    rupees = abs(amount_paise) // 100
    s = str(rupees)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last3
    return f"{'-' if neg else ''}₹{grouped}"


def determine_stage(days_overdue: int, settings: Settings) -> str:
    if days_overdue <= settings.gentle_max_days:
        return "gentle"
    if days_overdue <= settings.firm_max_days:
        return "firm"
    return "escalate"


def list_overdue_grouped(db: Session, settings: Settings, today: date | None = None) -> list[dict]:
    ref_today = today or date.today()
    rows = (
        db.query(Invoice, Customer)
        .join(Customer, Invoice.customer_id == Customer.id)
        .filter(Invoice.status.in_(["open", "partial"]))
        .all()
    )

    drafts_by_inv: dict[int, FollowupDraft] = {}
    for d in db.query(FollowupDraft).order_by(FollowupDraft.id.asc()).all():
        drafts_by_inv[d.invoice_id] = d

    grouped: dict[int, dict] = {}
    for inv, cust in rows:
        days_overdue = (ref_today - inv.due_date).days
        if days_overdue <= 0:
            continue
        suppressed = inv.promise_to_pay_date is not None and inv.promise_to_pay_date >= ref_today
        stage = determine_stage(days_overdue, settings)
        latest_draft = drafts_by_inv.get(inv.id)
        draft_stale = latest_draft is not None and (
            latest_draft.invoice_version_at_draft != inv.version or inv.status == "paid"
        )

        if cust.id not in grouped:
            grouped[cust.id] = {
                "customer_id": cust.id,
                "customer_name": cust.name,
                "customer_email": cust.email,
                "total_overdue_paise": 0,
                "invoices": [],
            }
        grouped[cust.id]["total_overdue_paise"] += inv.outstanding_paise
        grouped[cust.id]["invoices"].append(
            {
                "id": inv.id,
                "invoice_no": inv.invoice_no,
                "outstanding_paise": inv.outstanding_paise,
                "due_date": inv.due_date.isoformat(),
                "days_overdue": days_overdue,
                "stage": stage,
                "status": inv.status,
                "suppressed_until": inv.promise_to_pay_date.isoformat() if suppressed else None,
                "has_stale_draft": draft_stale,
            }
        )

    result = list(grouped.values())
    for g in result:
        g["invoices"].sort(key=lambda x: -x["days_overdue"])
    result.sort(key=lambda x: -x["total_overdue_paise"])
    return result


def generate_followup_draft(
    db: Session,
    invoice_id: int,
    settings: Settings,
    today: date | None = None,
    actor: str = "finance_user",
) -> dict:
    ref_today = today or date.today()
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if inv is None:
        raise NotFoundError("Invoice", invoice_id)
    if inv.status == "paid":
        raise ConflictError("INVOICE_PAID", f"Invoice {inv.invoice_no} is already paid")
    if inv.status == "disputed":
        raise ConflictError(
            "INVOICE_DISPUTED",
            f"Invoice {inv.invoice_no} is disputed ({inv.disputed_reason or 'no reason'}); excluded from reminders",
        )

    cust = db.query(Customer).filter(Customer.id == inv.customer_id).first()
    cust_name = cust.name if cust else "Customer"
    cust_email = cust.email if cust else None

    days_overdue = max(1, (ref_today - inv.due_date).days)
    stage = determine_stage(days_overdue, settings)
    amt_str = format_paise_inr(inv.outstanding_paise)

    if stage == "gentle":
        subject = f"Payment Reminder: Invoice {inv.invoice_no} ({amt_str})"
        body = (
            f"Dear {cust_name} Accounts Team,\n\n"
            f"This is a gentle reminder that invoice {inv.invoice_no} for {amt_str} "
            f"was due on {inv.due_date.isoformat()} ({days_overdue} day(s) ago).\n\n"
            f"If payment has been initiated, please reply with the UTR reference.\n\n"
            f"Regards,\nAccounts Receivable"
        )
    elif stage == "firm":
        subject = f"Action Required: Overdue Invoice {inv.invoice_no} ({amt_str})"
        body = (
            f"Dear {cust_name} Finance Team,\n\n"
            f"Invoice {inv.invoice_no} for {amt_str} is now {days_overdue} days past its due date "
            f"({inv.due_date.isoformat()}).\n\n"
            f"Please prioritize settlement and share the expected payment date.\n\n"
            f"Regards,\nAccounts Receivable"
        )
    else:
        subject = (
            f"Escalation Notice: Invoice {inv.invoice_no} Overdue {days_overdue} Days ({amt_str})"
        )
        body = (
            f"Dear {cust_name} Management & Finance Team,\n\n"
            f"Invoice {inv.invoice_no} for {amt_str} (due {inv.due_date.isoformat()}) is overdue by "
            f"{days_overdue} days.\n\n"
            f"Please settle the outstanding balance within 48 hours or confirm a payment commitment.\n\n"
            f"Regards,\nAR Escalations"
        )

    draft = FollowupDraft(
        invoice_id=inv.id,
        stage=stage,
        subject=subject,
        body=body,
        invoice_version_at_draft=inv.version,
        status="draft",
    )
    db.add(draft)
    record_audit(
        db,
        action="DRAFT_FOLLOWUP",
        entity_type="invoice",
        entity_id=inv.id,
        after={"invoice_no": inv.invoice_no, "stage": stage, "has_email": cust_email is not None},
        actor=actor,
    )
    db.commit()

    return {
        "draft_id": draft.id,
        "invoice_id": inv.id,
        "invoice_no": inv.invoice_no,
        "customer_name": cust_name,
        "customer_email": cust_email,
        "missing_email_warning": cust_email is None,
        "stage": stage,
        "days_overdue": days_overdue,
        "subject": subject,
        "body": body,
        "draft_only": True,
        "stale": False,
    }


def snooze_invoice_followup(
    db: Session, invoice_id: int, promise_to_pay_date: date, actor: str = "finance_user"
) -> dict:
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if inv is None:
        raise NotFoundError("Invoice", invoice_id)
    before_ptp = inv.promise_to_pay_date.isoformat() if inv.promise_to_pay_date else None
    inv.promise_to_pay_date = promise_to_pay_date
    record_audit(
        db,
        action="SNOOZE_FOLLOWUP",
        entity_type="invoice",
        entity_id=inv.id,
        before={"promise_to_pay_date": before_ptp},
        after={"promise_to_pay_date": promise_to_pay_date.isoformat()},
        actor=actor,
    )
    db.commit()
    return {
        "invoice_id": inv.id,
        "invoice_no": inv.invoice_no,
        "promise_to_pay_date": promise_to_pay_date.isoformat(),
    }
