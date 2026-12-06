from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, UniqueConstraint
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

