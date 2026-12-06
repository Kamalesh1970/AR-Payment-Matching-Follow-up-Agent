from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

from app.exceptions import ValidationDomainError

CURRENCY_EXPONENTS: dict[str, int] = {
    "INR": 2,
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "SGD": 2,
    "AED": 2,
    "JPY": 0,
    "KWD": 3,
    "BHD": 3,
}


def get_exponent(currency: str) -> int:
    code = currency.strip().upper()
    if code not in CURRENCY_EXPONENTS:
        raise ValidationDomainError(f"Unsupported ISO 4217 currency: {currency}")
    return CURRENCY_EXPONENTS[code]


def parse_amount_to_minor(raw: str | int | Decimal, currency: str = "INR") -> int:
    exp = get_exponent(currency)
    scale = Decimal(10) ** exp
    if isinstance(raw, int):
        return raw * int(scale)
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValidationDomainError("Amount must be finite")
        return int((raw * scale).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))

    text = str(raw).strip()
    if not text:
        raise ValidationDomainError("Amount cannot be empty")
    for sym in ("₹", "$", "€", "£", "INR", "USD", "EUR", "GBP", "JPY", "KWD", "Rs.", "Rs"):
        text = text.replace(sym, "")
    text = text.replace(",", "").replace(" ", "")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValidationDomainError(f"Invalid amount format: {raw!r}") from exc
    if not dec.is_finite():
        raise ValidationDomainError(f"Non-finite amount: {raw!r}")
    return int((dec * scale).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def convert_minor_amount(
    amount_minor: int,
    from_currency: str,
    to_currency: str,
    rate: Decimal,
) -> int:
    if from_currency.upper() == to_currency.upper():
        return amount_minor
    if rate <= 0:
        raise ValidationDomainError("FX rate must be positive")
    from_exp = get_exponent(from_currency)
    to_exp = get_exponent(to_currency)
    major = Decimal(amount_minor) / (Decimal(10) ** from_exp)
    converted_major = major * rate
    converted_minor = (converted_major * (Decimal(10) ** to_exp)).quantize(
        Decimal("1"), rounding=ROUND_HALF_EVEN
    )
    return int(converted_minor)


def format_minor(amount_minor: int, currency: str = "INR") -> str:
    code = currency.strip().upper()
    exp = CURRENCY_EXPONENTS.get(code, 2)
    neg = amount_minor < 0
    major = Decimal(abs(amount_minor)) / (Decimal(10) ** exp)
    prefix = "₹" if code == "INR" else f"{code} "
    if exp == 0:
        return f"{'-' if neg else ''}{prefix}{int(major):,}"
    return f"{'-' if neg else ''}{prefix}{major:,.{exp}f}"

