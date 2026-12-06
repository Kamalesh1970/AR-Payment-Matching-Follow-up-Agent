from datetime import date
from typing import Any

from app.exceptions import ValidationDomainError
from app.services.currency import parse_amount_to_minor
from app.services.feeds.base import FeedParseResult, ParsedFeedTxn
from app.services.normalizer import normalize_text


class MockBankFeedProvider:
    provider_id = "mock_bank"

    def parse(self, payload: dict[str, Any]) -> FeedParseResult:
        events = payload.get("events")
        if not isinstance(events, list):
            raise ValidationDomainError("Mock feed payload must contain an 'events' list")

        result = FeedParseResult()
        for idx, item in enumerate(events):
            if not isinstance(item, dict):
                result.errors.append({"index": idx, "error": "Event item must be an object"})
                continue
            try:
                ext_ref = str(item.get("external_ref", "")).strip()
                payer = normalize_text(str(item.get("payer_name", "")), max_len=200)
                if not ext_ref or not payer:
                    raise ValidationDomainError("external_ref and payer_name are required")

                currency = str(item.get("currency", "INR")).strip().upper()
                amt = parse_amount_to_minor(item.get("amount", ""), currency)
                tdate = date.fromisoformat(str(item.get("txn_date", "")).strip())
                note = normalize_text(str(item.get("note", "")), max_len=1000)
                acct = str(item["payer_account"]).strip() if item.get("payer_account") else None
                kind = str(item.get("type", "credit")).strip().lower()
                is_rev = kind in ("reversal", "chargeback") or amt < 0
                if is_rev and amt > 0:
                    amt = -amt

                result.txns.append(
                    ParsedFeedTxn(
                        external_ref=ext_ref,
                        amount_minor=amt,
                        currency=currency,
                        payer_name=payer,
                        payer_account=acct,
                        note=note,
                        txn_date=tdate,
                        is_reversal=is_rev,
                        reversed_external_ref=item.get("reversed_ref"),
                    )
                )
            except (ValidationDomainError, ValueError, KeyError) as exc:
                result.errors.append({"index": idx, "error": str(exc)})

        return result

