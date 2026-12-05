import json
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db import get_connection, init_db, reset_db
from matcher import match_transaction, route_confidence


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="AR Payment Matching & Follow-up Agent", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ApproveRequest(BaseModel):
    invoice_ids: Optional[List[int]] = None


def log_audit(conn, action: str, details: str) -> None:
    conn.execute(
        "INSERT INTO audit_log (action, details, timestamp) VALUES (?, ?, ?)",
        (action, details, datetime.now().isoformat(timespec="seconds")),
    )


def format_inr(amount: float) -> str:
    """Format number in Indian Rupee grouping (e.g. ₹1,45,000)."""
    neg = amount < 0
    n = int(round(abs(amount)))
    s = str(n)
    if len(s) <= 3:
        res = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        res = ",".join(reversed(parts)) + "," + last3
    return f"{'-' if neg else ''}₹{res}"


def enrich_suggestion(row, inv_map: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    invoice_ids = json.loads(row["invoice_ids_json"])
    reasons = json.loads(row["reasons_json"])
    invoices = [inv_map[iid] for iid in invoice_ids if iid in inv_map]
    confidence = float(row["confidence"])
    return {
        "id": row["id"],
        "txn_id": row["txn_id"],
        "invoice_ids": invoice_ids,
        "invoices": invoices,
        "total": float(row["total"]),
        "variance": float(row["variance"]),
        "confidence": confidence,
        "routing": route_confidence(confidence),
        "reasons": reasons,
        "status": row["status"],
    }


def get_invoice_map(conn) -> Dict[int, Dict[str, Any]]:
    today = date.today()
    rows = conn.execute(
        """
        SELECT i.*, c.name AS customer_name
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        """
    ).fetchall()
    inv_map: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        due = date.fromisoformat(r["due_date"])
        age_days = (today - due).days
        inv_map[r["id"]] = {
            "id": r["id"],
            "invoice_no": r["invoice_no"],
            "customer_id": r["customer_id"],
            "customer_name": r["customer_name"],
            "amount": float(r["amount"]),
            "due_date": r["due_date"],
            "status": r["status"],
            "age_days": age_days,
            "overdue": age_days > 0 and r["status"] != "paid",
        }
    return inv_map


def run_match_for_txn(conn, txn_id: int) -> List[Dict[str, Any]]:
    txn_row = conn.execute("SELECT * FROM bank_txns WHERE id = ?", (txn_id,)).fetchone()
    if not txn_row:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if txn_row["status"] == "approved":
        raise HTTPException(status_code=400, detail="Transaction is already approved")

    customers = [dict(r) for r in conn.execute("SELECT * FROM customers").fetchall()]
    open_invoices = [
        dict(r)
        for r in conn.execute("SELECT * FROM invoices WHERE status IN ('open', 'partial')").fetchall()
    ]

    matches = match_transaction(dict(txn_row), customers, open_invoices)

    # Clear old pending suggestions for this transaction
    conn.execute("DELETE FROM suggestions WHERE txn_id = ? AND status = 'pending'", (txn_id,))

    for m in matches:
        conn.execute(
            """
            INSERT INTO suggestions (txn_id, invoice_ids_json, total, variance, confidence, reasons_json, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                txn_id,
                json.dumps(m["invoice_ids"]),
                m["total"],
                m["variance"],
                m["confidence"],
                json.dumps(m["reasons"]),
            ),
        )

    new_status = "suggested" if matches else "unmatched"
    conn.execute("UPDATE bank_txns SET status = ? WHERE id = ?", (new_status, txn_id))

    log_audit(
        conn,
        "RUN_MATCH",
        f"Matched txn #{txn_id} ({txn_row['payer_name']}, {format_inr(txn_row['amount'])}): {len(matches)} suggestion(s) generated",
    )
    conn.commit()

    inv_map = get_invoice_map(conn)
    s_rows = conn.execute(
        "SELECT * FROM suggestions WHERE txn_id = ? ORDER BY confidence DESC, id ASC", (txn_id,)
    ).fetchall()
    return [enrich_suggestion(r, inv_map) for r in s_rows]


@app.get("/api/transactions")
def list_transactions():
    conn = get_connection()
    inv_map = get_invoice_map(conn)
    txns = conn.execute("SELECT * FROM bank_txns ORDER BY id ASC").fetchall()
    sugg_rows = conn.execute(
        "SELECT * FROM suggestions ORDER BY confidence DESC, id ASC"
    ).fetchall()

    suggs_by_txn: Dict[int, List[Dict[str, Any]]] = {}
    for s in sugg_rows:
        suggs_by_txn.setdefault(s["txn_id"], []).append(enrich_suggestion(s, inv_map))

    result = []
    for t in txns:
        t_suggs = suggs_by_txn.get(t["id"], [])
        best = next((s for s in t_suggs if s["status"] == "approved"), None)
        if not best:
            best = next((s for s in t_suggs if s["status"] == "pending"), None)
        if not best and t_suggs:
            best = t_suggs[0]
        result.append(
            {
                "id": t["id"],
                "amount": float(t["amount"]),
                "payer_name": t["payer_name"],
                "note": t["note"],
                "date": t["date"],
                "status": t["status"],
                "best_suggestion": best,
                "suggestions": t_suggs,
            }
        )
    conn.close()
    return result


@app.post("/api/transactions/{txn_id}/match")
def match_single_transaction(txn_id: int):
    conn = get_connection()
    try:
        suggestions = run_match_for_txn(conn, txn_id)
        return {"txn_id": txn_id, "suggestions": suggestions}
    finally:
        conn.close()


@app.post("/api/match-all")
def match_all_transactions():
    conn = get_connection()
    try:
        txns = conn.execute(
            "SELECT id FROM bank_txns WHERE status != 'approved' ORDER BY id ASC"
        ).fetchall()
        matched_count = 0
        for t in txns:
            suggs = run_match_for_txn(conn, t["id"])
            if suggs:
                matched_count += 1
        return {"processed": len(txns), "matched": matched_count}
    finally:
        conn.close()


@app.post("/api/suggestions/{suggestion_id}/approve")
def approve_suggestion(suggestion_id: int, body: Optional[ApproveRequest] = None):
    conn = get_connection()
    try:
        sugg = conn.execute(
            "SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)
        ).fetchone()
        if not sugg:
            raise HTTPException(status_code=404, detail="Suggestion not found")
        if sugg["status"] == "approved":
            raise HTTPException(status_code=400, detail="Suggestion already approved")

        txn = conn.execute(
            "SELECT * FROM bank_txns WHERE id = ?", (sugg["txn_id"],)
        ).fetchone()
        if not txn:
            raise HTTPException(status_code=404, detail="Transaction not found")

        invoice_ids = (
            body.invoice_ids
            if body is not None and body.invoice_ids is not None
            else json.loads(sugg["invoice_ids_json"])
        )
        if not invoice_ids:
            raise HTTPException(status_code=400, detail="At least one invoice must be selected")

        placeholders = ",".join("?" for _ in invoice_ids)
        inv_rows = conn.execute(
            f"SELECT * FROM invoices WHERE id IN ({placeholders}) ORDER BY due_date ASC, id ASC",
            invoice_ids,
        ).fetchall()
        if len(inv_rows) != len(set(invoice_ids)):
            raise HTTPException(status_code=404, detail="One or more selected invoices not found")

        total = sum(float(r["amount"]) for r in inv_rows)
        payment = float(txn["amount"])
        variance = total - payment

        # Update suggestion with potentially edited invoice_ids
        conn.execute(
            """
            UPDATE suggestions
            SET invoice_ids_json = ?, total = ?, variance = ?, status = 'approved'
            WHERE id = ?
            """,
            (json.dumps([r["id"] for r in inv_rows]), total, variance, suggestion_id),
        )
        # Reject other pending suggestions for the same txn
        conn.execute(
            "UPDATE suggestions SET status = 'rejected' WHERE txn_id = ? AND id != ? AND status = 'pending'",
            (txn["id"], suggestion_id),
        )

        # Allocate payment oldest-first to mark invoices paid or partial
        remaining = payment
        inv_nos = []
        for idx, inv in enumerate(inv_rows):
            inv_nos.append(inv["invoice_no"])
            inv_amt = float(inv["amount"])
            if remaining >= inv_amt or variance <= 0:
                new_inv_status = "paid"
                remaining = max(0.0, remaining - inv_amt)
            elif remaining > 0:
                new_inv_status = "partial"
                remaining = 0.0
            else:
                # If multiple invoices and payment ran out, mark last covered as partial or leave open
                new_inv_status = "partial" if idx == len(inv_rows) - 1 else "open"
            conn.execute(
                "UPDATE invoices SET status = ? WHERE id = ?", (new_inv_status, inv["id"])
            )

        conn.execute("UPDATE bank_txns SET status = 'approved' WHERE id = ?", (txn["id"],))

        var_note = (
            "exact match"
            if variance == 0
            else f"{'SHORT' if variance > 0 else 'EXCESS'} {format_inr(abs(variance))}"
        )
        log_audit(
            conn,
            "APPROVE_MATCH",
            f"Approved txn #{txn['id']} ({txn['payer_name']}, {format_inr(payment)}) -> {', '.join(inv_nos)} ({var_note})",
        )
        conn.commit()
        return {"status": "approved", "txn_id": txn["id"], "invoice_nos": inv_nos, "variance": variance}
    finally:
        conn.close()


@app.post("/api/suggestions/{suggestion_id}/reject")
def reject_suggestion(suggestion_id: int):
    conn = get_connection()
    try:
        sugg = conn.execute(
            "SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)
        ).fetchone()
        if not sugg:
            raise HTTPException(status_code=404, detail="Suggestion not found")

        conn.execute("UPDATE suggestions SET status = 'rejected' WHERE id = ?", (suggestion_id,))

        pending_left = conn.execute(
            "SELECT COUNT(*) FROM suggestions WHERE txn_id = ? AND status = 'pending'",
            (sugg["txn_id"],),
        ).fetchone()[0]
        if pending_left == 0:
            conn.execute(
                "UPDATE bank_txns SET status = 'rejected' WHERE id = ?", (sugg["txn_id"],)
            )

        log_audit(
            conn,
            "REJECT_MATCH",
            f"Rejected suggestion #{suggestion_id} for txn #{sugg['txn_id']}",
        )
        conn.commit()
        return {"status": "rejected", "suggestion_id": suggestion_id}
    finally:
        conn.close()


@app.get("/api/invoices")
def list_invoices():
    conn = get_connection()
    inv_map = get_invoice_map(conn)
    conn.close()
    return sorted(inv_map.values(), key=lambda x: x["id"])


def get_stage(days_overdue: int) -> str:
    if days_overdue <= 7:
        return "Gentle reminder"
    if days_overdue <= 21:
        return "Firm reminder"
    return "Escalate"


@app.get("/api/overdue")
def list_overdue():
    conn = get_connection()
    inv_map = get_invoice_map(conn)
    conn.close()

    grouped: Dict[int, Dict[str, Any]] = {}
    for inv in inv_map.values():
        if inv["status"] != "paid" and inv["age_days"] > 0:
            cid = inv["customer_id"]
            if cid not in grouped:
                grouped[cid] = {
                    "customer_id": cid,
                    "customer_name": inv["customer_name"],
                    "total_overdue": 0.0,
                    "invoices": [],
                }
            stage = get_stage(inv["age_days"])
            item = {**inv, "stage": stage}
            grouped[cid]["invoices"].append(item)
            grouped[cid]["total_overdue"] += inv["amount"]

    result = list(grouped.values())
    for g in result:
        g["invoices"].sort(key=lambda x: -x["age_days"])
    result.sort(key=lambda x: -x["total_overdue"])
    return result


@app.post("/api/followup/draft/{invoice_id}")
def generate_followup_draft(invoice_id: int):
    conn = get_connection()
    inv_map = get_invoice_map(conn)
    inv = inv_map.get(invoice_id)
    if not inv:
        conn.close()
        raise HTTPException(status_code=404, detail="Invoice not found")

    days_overdue = max(1, inv["age_days"])
    stage = get_stage(days_overdue)
    amt_str = format_inr(inv["amount"])

    if stage == "Gentle reminder":
        subject = f"Friendly Payment Reminder: {inv['invoice_no']} ({amt_str})"
        body = (
            f"Hi {inv['customer_name']} Accounts Team,\n\n"
            f"Hope you are doing well. This is a gentle reminder that invoice {inv['invoice_no']} "
            f"for {amt_str} was due on {inv['due_date']} ({days_overdue} day(s) ago).\n\n"
            f"If payment has already been initiated, please share the UTR/reference number so we can "
            f"reconcile it promptly.\n\n"
            f"Warm regards,\nAccounts Receivable Team"
        )
    elif stage == "Firm reminder":
        subject = f"Action Required: Overdue Invoice {inv['invoice_no']} ({amt_str})"
        body = (
            f"Dear {inv['customer_name']} Finance Team,\n\n"
            f"Our records show invoice {inv['invoice_no']} for {amt_str} remains unpaid and is now "
            f"{days_overdue} days past its due date ({inv['due_date']}).\n\n"
            f"Please prioritize settlement at the earliest and confirm the expected payment date "
            f"by replying to this email.\n\n"
            f"Regards,\nAccounts Receivable Team"
        )
    else:
        subject = f"URGENT Escalation: Invoice {inv['invoice_no']} Overdue {days_overdue} Days ({amt_str})"
        body = (
            f"Dear {inv['customer_name']} Management & Finance Team,\n\n"
            f"Invoice {inv['invoice_no']} for {amt_str} (due {inv['due_date']}) is now critically "
            f"overdue by {days_overdue} days.\n\n"
            f"Despite prior follow-ups, we have not received payment or remittance advice. "
            f"Please treat this as urgent and settle the balance within 48 hours to avoid account hold.\n\n"
            f"Sincerely,\nAR Escalations Desk"
        )

    log_audit(
        conn,
        "DRAFT_FOLLOWUP",
        f"Generated {stage} draft for {inv['invoice_no']} ({inv['customer_name']}, {amt_str})",
    )
    conn.commit()
    conn.close()

    return {
        "invoice_id": invoice_id,
        "invoice_no": inv["invoice_no"],
        "customer_name": inv["customer_name"],
        "stage": stage,
        "days_overdue": days_overdue,
        "subject": subject,
        "body": body,
        "draft_only": True,
    }


@app.get("/api/audit")
def list_audit():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/reset")
def reset_demo_data():
    reset_db()
    return {"status": "reset", "message": "Demo data reseeded"}

