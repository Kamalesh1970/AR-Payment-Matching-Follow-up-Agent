import csv
import io
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Protocol

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ValidationDomainError
from app.models import FxRate
from app.services.audit import record_audit
from app.services.currency import get_exponent


@dataclass
class RateQuote:
    base_currency: str
    quote_currency: str
    rate: Decimal
    as_of_date: date
    source: str


class RateProvider(Protocol):
    def get_rate(
        self, base_currency: str, quote_currency: str, on_date: date
    ) -> RateQuote | None: ...


class ManualRateProvider:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._staleness_days = settings.fx_staleness_days

    def get_rate(self, base_currency: str, quote_currency: str, on_date: date) -> RateQuote | None:
        base = base_currency.strip().upper()
        quote = quote_currency.strip().upper()
        if base == quote:
            return RateQuote(base, quote, Decimal("1"), on_date, "identity")

        min_date = on_date - timedelta(days=self._staleness_days)
        row = (
            self._db.query(FxRate)
            .filter(
                FxRate.base_currency == base,
                FxRate.quote_currency == quote,
                FxRate.as_of_date <= on_date,
                FxRate.as_of_date >= min_date,
            )
            .order_by(FxRate.as_of_date.desc(), FxRate.id.desc())
            .first()
        )
        if row is None:
            return None
        return RateQuote(
            base_currency=row.base_currency,
            quote_currency=row.quote_currency,
            rate=Decimal(str(row.rate)),
            as_of_date=row.as_of_date,
            source=row.source,
        )


def upsert_fx_rate(
    db: Session,
    base_currency: str,
    quote_currency: str,
    rate: Decimal,
    as_of_date: date,
    source: str = "manual",
    actor: str = "finance_user",
) -> FxRate:
    base = base_currency.strip().upper()
    quote = quote_currency.strip().upper()
    get_exponent(base)
    get_exponent(quote)
    if rate <= 0:
        raise ValidationDomainError("FX rate must be greater than zero")

    existing = (
        db.query(FxRate)
        .filter(
            FxRate.base_currency == base,
            FxRate.quote_currency == quote,
            FxRate.as_of_date == as_of_date,
            FxRate.source == source,
        )
        .first()
    )
    if existing is not None:
        before = {"rate": str(existing.rate)}
        existing.rate = rate
        record_audit(
            db,
            action="UPSERT_FX_RATE",
            entity_type="fx_rate",
            entity_id=existing.id,
            before=before,
            after={"rate": str(rate), "base": base, "quote": quote},
            actor=actor,
        )
        db.commit()
        return existing

    row = FxRate(
        base_currency=base,
        quote_currency=quote,
        rate=rate,
        as_of_date=as_of_date,
        source=source,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="UPSERT_FX_RATE",
        entity_type="fx_rate",
        entity_id=row.id,
        after={"rate": str(rate), "base": base, "quote": quote, "as_of": as_of_date.isoformat()},
        actor=actor,
    )
    db.commit()
    return row


def import_fx_rates_csv(db: Session, raw_bytes: bytes, actor: str = "finance_user") -> dict:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationDomainError("CSV must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationDomainError("CSV has no header row")

    required = {"base_currency", "quote_currency", "rate", "as_of_date"}
    if not required.issubset({h.strip() for h in reader.fieldnames}):
        missing = sorted(required - {h.strip() for h in reader.fieldnames})
        raise ValidationDomainError(f"Missing CSV columns: {', '.join(missing)}")

    inserted = 0
    errors: list[dict] = []
    for idx, row in enumerate(reader, start=2):
        try:
            base = (row.get("base_currency") or "").strip().upper()
            quote = (row.get("quote_currency") or "").strip().upper()
            rate = Decimal((row.get("rate") or "").strip())
            as_of = date.fromisoformat((row.get("as_of_date") or "").strip())
            source = (row.get("source") or "csv").strip() or "csv"
            upsert_fx_rate(db, base, quote, rate, as_of, source=source, actor=actor)
            inserted += 1
        except (ValidationDomainError, InvalidOperation, ValueError) as exc:
            errors.append({"row": idx, "error": str(exc)})

    return {"inserted": inserted, "errors": errors}
