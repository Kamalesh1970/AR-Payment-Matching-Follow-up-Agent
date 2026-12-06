import re
from decimal import Decimal, InvalidOperation

from app.exceptions import ValidationDomainError

_COMPANY_SUFFIXES = re.compile(
    r"\b(PVT|PRIVATE|LTD|LIMITED|LLP|INC|CORP|CO|ENTERPRISES)\b\.?", re.IGNORECASE
)
_INV_REF_PATTERN = re.compile(
    r"(?:inv(?:oice)?(?:\s*(?:no\.?|number|#))?[\s:\-\/]*)(\d{3,10})", re.IGNORECASE
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ACCT_RE = re.compile(r"\b\d{9,18}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?)?\b[6-9]\d{9}\b")


def normalize_text(text: str | None, max_len: int = 1000) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def normalize_payer_name(name: str | None) -> str:
    cleaned = normalize_text(name, max_len=200)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    cleaned = _COMPANY_SUFFIXES.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().upper()


def parse_inr_to_paise(raw: str | int | Decimal) -> int:
    if isinstance(raw, int):
        return raw * 100
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValidationDomainError("Amount must be finite")
        return int((raw * 100).quantize(Decimal("1")))

    text = str(raw).strip()
    if not text:
        raise ValidationDomainError("Amount cannot be empty")
    text = text.replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "")
    text = text.replace(",", "").replace(" ", "")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValidationDomainError(f"Invalid amount format: {raw!r}") from exc
    if not dec.is_finite():
        raise ValidationDomainError(f"Non-finite amount: {raw!r}")
    return int((dec * 100).quantize(Decimal("1")))


def extract_invoice_refs(note: str | None) -> list[str]:
    if not note:
        return []
    seen: list[str] = []
    for num in _INV_REF_PATTERN.findall(note):
        ref = f"INV-{num}"
        if ref not in seen:
            seen.append(ref)
    return seen


def mask_pii(text: str) -> str:
    masked = _EMAIL_RE.sub("[EMAIL]", text)
    masked = _PHONE_RE.sub("[PHONE]", masked)
    masked = _ACCT_RE.sub("[ACCOUNT]", masked)
    return masked


def sanitize_csv_cell(value: str | int | float | None) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text

