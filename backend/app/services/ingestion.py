import csv
import io
from datetime import date

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ValidationDomainError
from app.models import BankTxn, Customer, Invoice
from app.seed.data import compute_dedupe_hash
from app.services.audit import record_audit
from app.services.currency import parse_amount_to_minor
from app.services.normalizer import normalize_text


def _decode_csv(raw_bytes: bytes, max_rows: int) -> list[dict[str, str]]:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationDomainError("CSV must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationDomainError("CSV file has no header row")

    rows: list[dict[str, str]] = []
    for idx, row in enumerate(reader, start=1):
        if idx > max_rows:
            raise ValidationDomainError(f"CSV exceeds maximum allowed rows ({max_rows})")
        rows.append({(k or "").strip(): (v or "").strip() for k, v in row.items()})
    return rows


def import_invoices_csv(
    db: Session, raw_bytes: bytes, settings: Settings, actor: str = "finance_user"
) -> dict:
    rows = _decode_csv(raw_bytes, settings.max_csv_rows)
    required = {"invoice_no", "customer_name", "amount", "issue_date", "due_date"}
    if rows and not required.issubset(rows[0].keys()):
        missing = sorted(required - set(rows[0].keys()))
        raise ValidationDomainError(f"Missing required CSV columns: {', '.join(missing)}")

    existing_customers = {c.name.lower(): c for c in db.query(Customer).all()}
    existing_invs = {i.invoice_no.upper() for i in db.query(Invoice.invoice_no).all()}

    inserted = 0
    skipped = 0
    errors: list[dict] = []

    for idx, row in enumerate(rows, start=2):
        inv_no = row.get("invoice_no", "").upper()
        cust_name = row.get("customer_name", "")
        if not inv_no or not cust_name:
            errors.append({"row": idx, "error": "invoice_no and customer_name are required"})
            continue
        if inv_no in existing_invs:
            skipped += 1
            continue
        currency = (row.get("currency") or "INR").strip().upper()
        try:
            amount_paise = parse_amount_to_minor(row.get("amount", ""), currency)
            issue_d = date.fromisoformat(row.get("issue_date", ""))
            due_d = date.fromisoformat(row.get("due_date", ""))
        except (ValidationDomainError, ValueError) as exc:
            errors.append({"row": idx, "error": str(exc)})
            continue

        cust = existing_customers.get(cust_name.lower())
        if cust is None:
            cust = Customer(name=cust_name, aliases_json="[]", bank_accounts_json="[]")
            db.add(cust)
            db.flush()
            existing_customers[cust_name.lower()] = cust

        status = row.get("status", "open").lower() or "open"
        if status not in {"open", "partial", "paid", "disputed"}:
            status = "open"

        db.add(
            Invoice(
                invoice_no=inv_no,
                customer_id=cust.id,
                amount_paise=amount_paise,
                paid_paise=amount_paise if status == "paid" else 0,
                currency=currency,
                issue_date=issue_d,
                due_date=due_d,
                status=status,
            )
        )
        existing_invs.add(inv_no)
        inserted += 1

    record_audit(
        db,
        action="IMPORT_INVOICES",
        entity_type="invoice",
        entity_id="csv",
        after={"inserted": inserted, "skipped": skipped, "errors": len(errors)},
        actor=actor,
    )
    db.commit()
    return {"inserted": inserted, "skipped": skipped, "errors": errors}


def import_bank_statement_csv(
    db: Session, raw_bytes: bytes, settings: Settings, actor: str = "finance_user"
) -> dict:
    rows = _decode_csv(raw_bytes, settings.max_csv_rows)
    required = {"amount", "payer_name", "txn_date"}
    if rows and not required.issubset(rows[0].keys()):
        missing = sorted(required - set(rows[0].keys()))
        raise ValidationDomainError(f"Missing required CSV columns: {', '.join(missing)}")

    existing_refs = {
        r[0] for r in db.query(BankTxn.external_ref).filter(BankTxn.external_ref.isnot(None)).all()
    }
    existing_hashes = {r[0] for r in db.query(BankTxn.dedupe_hash).all()}

    inserted = 0
    duplicates = 0
    errors: list[dict] = []

    for idx, row in enumerate(rows, start=2):
        payer = normalize_text(row.get("payer_name", ""), max_len=200)
        note = normalize_text(row.get("note", ""), max_len=settings.max_note_length)
        ext_ref = row.get("external_ref") or None
        acct = row.get("payer_account") or None

        if not payer:
            errors.append({"row": idx, "error": "payer_name is required"})
            continue
        currency = (row.get("currency") or "INR").strip().upper()
        try:
            amount_paise = parse_amount_to_minor(row.get("amount", ""), currency)
            txn_date = date.fromisoformat(row.get("txn_date", ""))
        except (ValidationDomainError, ValueError) as exc:
            errors.append({"row": idx, "error": str(exc)})
            continue

        d_hash = compute_dedupe_hash(amount_paise, txn_date, payer, note)
        if (ext_ref and ext_ref in existing_refs) or d_hash in existing_hashes:
            duplicates += 1
            continue

        status = "unapplied" if amount_paise <= 0 else "unmatched"
        db.add(
            BankTxn(
                external_ref=ext_ref,
                dedupe_hash=d_hash,
                amount_paise=amount_paise,
                currency=currency,
                payer_name=payer,
                payer_account=acct,
                note=note,
                txn_date=txn_date,
                status=status,
            )
        )
        if ext_ref:
            existing_refs.add(ext_ref)
        existing_hashes.add(d_hash)
        inserted += 1

    record_audit(
        db,
        action="IMPORT_BANK_STATEMENT",
        entity_type="bank_txn",
        entity_id="csv",
        after={"inserted": inserted, "duplicates": duplicates, "errors": len(errors)},
        actor=actor,
    )
    db.commit()
    return {"inserted": inserted, "duplicates": duplicates, "errors": errors}
