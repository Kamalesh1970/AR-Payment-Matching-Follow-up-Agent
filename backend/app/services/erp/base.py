from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol


@dataclass
class ErpCustomer:
    external_id: str
    name: str
    email: str | None = None
    usual_currency: str = "INR"


@dataclass
class ErpInvoice:
    external_id: str
    invoice_no: str
    customer_external_id: str
    amount_minor: int
    currency: str
    issue_date: date
    due_date: date
    status: str  # open | partial | paid | cancelled


@dataclass
class ErpReceiptPayload:
    idempotency_key: str
    allocation_id: int
    invoice_no: str
    customer_name: str
    amount_minor: int
    currency: str
    txn_date: date
    external_ref: str | None
    voucher_xml: str


class ErpConnector(Protocol):
    name: str

    def fetch_customers(self, since: datetime | None = None) -> list[ErpCustomer]: ...

    def fetch_open_invoices(self, since: datetime | None = None) -> list[ErpInvoice]: ...

    def post_receipt(self, receipt: ErpReceiptPayload) -> str: ...

    def health_check(self) -> dict[str, Any]: ...

