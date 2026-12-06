from datetime import datetime
from typing import Any

from app.services.erp.base import ErpCustomer, ErpInvoice, ErpReceiptPayload


class ZohoBooksConnector:
    """
    Interface skeleton for Zoho Books API.
    Required OAuth scopes: ZohoBooks.invoices.READ, ZohoBooks.contacts.READ,
    ZohoBooks.customerpayments.CREATE. Not connected to live Zoho Books.
    """

    name = "zoho_books"

    def fetch_customers(self, since: datetime | None = None) -> list[ErpCustomer]:
        raise NotImplementedError("ZohoBooksConnector requires live OAuth credentials")

    def fetch_open_invoices(self, since: datetime | None = None) -> list[ErpInvoice]:
        raise NotImplementedError("ZohoBooksConnector requires live OAuth credentials")

    def post_receipt(self, receipt: ErpReceiptPayload) -> str:
        raise NotImplementedError("ZohoBooksConnector requires live OAuth credentials")

    def health_check(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": False, "reason": "Interface skeleton only"}


class NetSuiteConnector:
    """
    Interface skeleton for Oracle NetSuite REST Web Services.
    Required OAuth 2.0 / TBA role permissions: Transactions (CustomerPayment: Create,
    Invoice: View), Lists (Customers: View). Not connected to live NetSuite.
    """

    name = "netsuite"

    def fetch_customers(self, since: datetime | None = None) -> list[ErpCustomer]:
        raise NotImplementedError("NetSuiteConnector requires live TBA/OAuth credentials")

    def fetch_open_invoices(self, since: datetime | None = None) -> list[ErpInvoice]:
        raise NotImplementedError("NetSuiteConnector requires live TBA/OAuth credentials")

    def post_receipt(self, receipt: ErpReceiptPayload) -> str:
        raise NotImplementedError("NetSuiteConnector requires live TBA/OAuth credentials")

    def health_check(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": False, "reason": "Interface skeleton only"}

