from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol


@dataclass
class ParsedFeedTxn:
    external_ref: str
    amount_minor: int
    currency: str
    payer_name: str
    payer_account: str | None
    note: str
    txn_date: date
    is_reversal: bool = False
    reversed_external_ref: str | None = None


@dataclass
class FeedParseResult:
    txns: list[ParsedFeedTxn] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)


class BankFeedProvider(Protocol):
    provider_id: str

    def parse(self, payload: dict[str, Any]) -> FeedParseResult: ...

