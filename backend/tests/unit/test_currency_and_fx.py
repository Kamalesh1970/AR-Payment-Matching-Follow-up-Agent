from decimal import Decimal

import pytest

from app.config import get_settings
from app.exceptions import ValidationDomainError
from app.services.currency import (
    convert_minor_amount,
    format_minor,
    get_exponent,
    parse_amount_to_minor,
)
from app.services.variance import classify_variance


def test_currency_exponents_and_parsing() -> None:
    assert get_exponent("JPY") == 0
    assert get_exponent("INR") == 2
    assert get_exponent("KWD") == 3
    assert parse_amount_to_minor("1000", "JPY") == 1000
    assert parse_amount_to_minor("10.500", "KWD") == 10500
    assert parse_amount_to_minor("$1,250.50", "USD") == 125050
    assert format_minor(14500000, "INR") == "₹145,000.00"
    assert format_minor(1000, "JPY") == "JPY 1,000"


def test_bankers_rounding_conversion() -> None:
    # 100.00 USD * 84.50 = 8450.00 INR = 845000 paise
    assert convert_minor_amount(10_000, "USD", "INR", Decimal("84.50")) == 845_000
    # Same currency returns identical minor units
    assert convert_minor_amount(5000, "USD", "USD", Decimal("1")) == 5000


def test_fx_rate_zero_or_negative_rejected() -> None:
    with pytest.raises(ValidationDomainError):
        convert_minor_amount(1000, "USD", "INR", Decimal("0"))


def test_fx_rounding_variance_label() -> None:
    settings = get_settings()
    v = classify_variance(845_000, 845_200, settings, is_cross_currency=True)
    assert v.variance_type == "SHORT"
    assert v.reason == "FX rounding"
