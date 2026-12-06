from datetime import date
from typing import Any

from app.exceptions import ValidationDomainError
from app.services.currency import parse_amount_to_minor
from app.services.feeds.base import FeedParseResult, ParsedFeedTxn
from app.services.normalizer import normalize_text


class AccountAggregatorProvider:
    """
    Documented adapter for an assumed Account Aggregator FI-notification payload.
    Not certified or tested against a live AA / FIP endpoint.
    """

    provider_id = "aa_mock"

    def parse(self, payload: dict[str, Any]) -> FeedParseResult:
        accounts = payload.get("accounts")
        if not isinstance(accounts, list):
            raise ValidationDomainError("AA payload must contain an 'accounts' list")

        result = FeedParseResult()
        for acc in accounts:
            masked_acct = str(acc.get("maskedAccNumber", "")).strip() or None
            txns = acc.get("transactions", [])
            if not isinstance(txns, list):
                result.errors.append({"account": masked_acct, "error": "transactions must be list"})
                continue
            for idx, tx in enumerate(txns):
                try:
                    ext_ref = str(tx.get("txnId", "")).strip()
                    narration = normalize_text(str(tx.get("narration", "")), max_len=1000)
                    payer = normalize_text(
                        str(tx.get("counterparty") or narration or "AA Sender"), max_len=200
                    )
                    currency = str(tx.get("currency", "INR")).strip().upper()
                    amt = parse_amount_to_minor(tx.get("amount", ""), currency)
                    tdate = date.fromisoformat(str(tx.get("valueDate", "")).strip())
                    is_rev = str(tx.get("type", "CREDIT")).upper() == "DEBIT"
                    if is_rev and amt > 0:
                        amt = -amt

                    if not ext_ref:
                        raise ValidationDomainError("txnId is required")

                    result.txns.append(
                        ParsedFeedTxn(
                            external_ref=ext_ref,
                            amount_minor=amt,
                            currency=currency,
                            payer_name=payer,
                            payer_account=masked_acct,
                            note=narration,
                            txn_date=tdate,
                            is_reversal=is_rev,
                            reversed_external_ref=tx.get("reversedTxnId"),
                        )
                    )
                except (ValidationDomainError, ValueError) as exc:
                    result.errors.append({"index": idx, "error": str(exc)})
        return result

