from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ApproveRequest(BaseModel):
    invoice_ids: list[int] | None = Field(default=None, examples=[[1, 2, 3]])
    acknowledge_variance: bool = False


class SnoozeRequest(BaseModel):
    promise_to_pay_date: date = Field(..., examples=["2026-12-15"])


class ReasonOut(BaseModel):
    signal: str
    value: float
    contribution: float
    detail: str


class InvoiceOut(BaseModel):
    id: int
    invoice_no: str
    customer_id: int
    customer_name: str
    amount_paise: int
    paid_paise: int
    outstanding_paise: int
    currency: str = "INR"
    issue_date: date
    due_date: date
    status: str
    disputed_reason: str | None = None
    promise_to_pay_date: date | None = None
    days_overdue: int


class SuggestionOut(BaseModel):
    id: int
    txn_id: int
    invoice_ids: list[int]
    invoices: list[InvoiceOut]
    matched_total_paise: int
    payment_currency: str = "INR"
    fx_rate_used: str | None = None
    fx_rate_date: str | None = None
    fx_source: str | None = None
    variance_paise: int
    variance_type: str
    variance_reason: str
    confidence: float
    rule_confidence: float | None = None
    learned_confidence: float | None = None
    drift_detected: bool = False
    routing: str
    reasons: list[ReasonOut]
    status: str
    was_overridden: bool


class BankTxnOut(BaseModel):
    id: int
    external_ref: str | None = None
    amount_paise: int
    currency: str = "INR"
    payer_name: str
    payer_account: str | None = None
    note: str
    txn_date: date
    status: str
    best_suggestion: SuggestionOut | None = None
    suggestions: list[SuggestionOut] = Field(default_factory=list)
