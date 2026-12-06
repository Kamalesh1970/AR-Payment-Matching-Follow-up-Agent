import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.services.currency import parse_amount_to_minor
from app.services.erp.base import ErpCustomer, ErpInvoice, ErpReceiptPayload


class LocalFileErpConnector:
    name = "local_file"

    def __init__(self, inbox_dir: str, outbox_dir: str) -> None:
        self._inbox = Path(inbox_dir)
        self._outbox = Path(outbox_dir)

    def fetch_customers(self, since: datetime | None = None) -> list[ErpCustomer]:
        path = self._inbox / "customers.json"
        if not path.exists():
            return []
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [
            ErpCustomer(
                external_id=str(item["external_id"]),
                name=str(item["name"]),
                email=item.get("email"),
                usual_currency=str(item.get("usual_currency", "INR")).upper(),
            )
            for item in raw
        ]

    def fetch_open_invoices(self, since: datetime | None = None) -> list[ErpInvoice]:
        path = self._inbox / "invoices.json"
        if not path.exists():
            return []
        raw = json.loads(path.read_text(encoding="utf-8"))
        results: list[ErpInvoice] = []
        for item in raw:
            cur = str(item.get("currency", "INR")).upper()
            amt_minor = (
                int(item["amount_minor"])
                if "amount_minor" in item
                else parse_amount_to_minor(item["amount"], cur)
            )
            results.append(
                ErpInvoice(
                    external_id=str(item["external_id"]),
                    invoice_no=str(item["invoice_no"]).upper(),
                    customer_external_id=str(item["customer_external_id"]),
                    amount_minor=amt_minor,
                    currency=cur,
                    issue_date=date.fromisoformat(str(item["issue_date"])),
                    due_date=date.fromisoformat(str(item["due_date"])),
                    status=str(item.get("status", "open")).lower(),
                )
            )
        return results

    def post_receipt(self, receipt: ErpReceiptPayload) -> str:
        self._outbox.mkdir(parents=True, exist_ok=True)
        safe_key = receipt.idempotency_key.replace("/", "_")
        json_path = self._outbox / f"receipt_{safe_key}.json"
        xml_path = self._outbox / f"receipt_{safe_key}.xml"

        # Idempotent: return same external reference if already written
        if json_path.exists():
            existing = json.loads(json_path.read_text(encoding="utf-8"))
            return str(existing["external_reference"])

        ext_ref = f"ERP-LF-{receipt.allocation_id}"
        payload = {
            "external_reference": ext_ref,
            "idempotency_key": receipt.idempotency_key,
            "allocation_id": receipt.allocation_id,
            "invoice_no": receipt.invoice_no,
            "customer_name": receipt.customer_name,
            "amount_minor": receipt.amount_minor,
            "currency": receipt.currency,
            "txn_date": receipt.txn_date.isoformat(),
            "bank_ref": receipt.external_ref,
        }
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        xml_path.write_text(receipt.voucher_xml, encoding="utf-8")
        return ext_ref

    def health_check(self) -> dict[str, Any]:
        return {
            "connector": self.name,
            "ok": True,
            "inbox_exists": self._inbox.exists(),
            "outbox_dir": str(self._outbox),
        }

