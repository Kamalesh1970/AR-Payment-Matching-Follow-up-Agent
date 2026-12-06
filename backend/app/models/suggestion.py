from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Suggestion(Base):
    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    txn_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bank_txns.id"), nullable=False, index=True
    )
    invoice_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    invoice_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    matched_total_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    fx_rate_used: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fx_rate_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    fx_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    variance_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    variance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    variance_reason: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    rule_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    learned_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    drift_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    routing: Mapped[str] = mapped_column(String(16), nullable=False)
    reasons_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    was_overridden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    edited_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
