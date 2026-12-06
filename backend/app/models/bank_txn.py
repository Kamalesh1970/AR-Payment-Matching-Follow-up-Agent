from datetime import date

from sqlalchemy import BigInteger, Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class BankTxn(Base):
    __tablename__ = "bank_txns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_ref: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    dedupe_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    payer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    payer_account: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    txn_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unmatched", index=True)
    parent_txn_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matched_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    approved_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
