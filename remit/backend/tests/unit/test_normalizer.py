from decimal import Decimal

import pytest

from app.exceptions import ValidationDomainError
from app.services.normalizer import (
    extract_invoice_refs,
    mask_pii,
    normalize_payer_name,
    normalize_text,
    parse_inr_to_paise,
    sanitize_csv_cell,
)


def test_extract_invoice_refs_variants() -> None:
    note = "Paid INV 1041, inv-1047, invoice no. 1052 and invoice #2001 plus INV/2002"
    assert extract_invoice_refs(note) == [
        "INV-1041",
        "INV-1047",
        "INV-1052",
        "INV-2001",
        "INV-2002",
    ]


def test_parse_inr_to_paise_formats() -> None:
    assert parse_inr_to_paise("₹1,45,000") == 14_500_000
    assert parse_inr_to_paise("25,000.50") == 2_500_050
    assert parse_inr_to_paise(Decimal("100.25")) == 10_025
    assert parse_inr_to_paise("-500") == -50_000


def test_parse_inr_rejects_invalid() -> None:
    with pytest.raises(ValidationDomainError):
        parse_inr_to_paise("abc")
    with pytest.raises(ValidationDomainError):
        parse_inr_to_paise("")


def test_normalize_payer_name_strips_suffixes() -> None:
    assert normalize_payer_name("ABC Traders Pvt. Ltd.") == "ABC TRADERS"


def test_oversized_note_truncated() -> None:
    long_note = "a" * 2500
    assert len(normalize_text(long_note, max_len=1000)) == 1000


def test_mask_pii_redacts_email_phone_account() -> None:
    text = "Contact accounts@abc.in or 9876543210 acct 123456789012"
    masked = mask_pii(text)
    assert "[EMAIL]" in masked
    assert "[PHONE]" in masked
    assert "[ACCOUNT]" in masked


def test_csv_formula_injection_sanitized() -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("normal text") == "normal text"

