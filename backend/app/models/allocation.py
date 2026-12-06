from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Allocation(Base):
    __tablename__ = "allocations"
    __table_args__ = (UniqueConstraint("txn_id", "invoice_id", name="uq_txn_invoice"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    txn_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bank_txns.id"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoices.id"), nullable=False, index=True
    )
    suggestion_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("suggestions.id"), nullable=False
    )
    allocated_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    fx_rate_used: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fx_rate_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    fx_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
