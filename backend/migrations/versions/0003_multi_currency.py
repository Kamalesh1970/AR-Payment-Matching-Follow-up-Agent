"""Add multi-currency columns and fx_rates table

Revision ID: 0003_multi_currency
Revises: 0002_auth_rbac
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_multi_currency"
down_revision: str | Sequence[str] | None = "0002_auth_rbac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fx_rates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("base_currency", sa.String(length=3), nullable=False),
        sa.Column("quote_currency", sa.String(length=3), nullable=False),
        sa.Column("rate", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "base_currency", "quote_currency", "as_of_date", "source", name="uq_fx_rate"
        ),
    )
    op.create_index("ix_fx_rates_base_currency", "fx_rates", ["base_currency"])
    op.create_index("ix_fx_rates_quote_currency", "fx_rates", ["quote_currency"])
    op.create_index("ix_fx_rates_as_of_date", "fx_rates", ["as_of_date"])

    op.add_column(
        "customers",
        sa.Column("usual_currency", sa.String(length=3), nullable=False, server_default="INR"),
    )
    op.add_column(
        "invoices", sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR")
    )
    op.add_column(
        "bank_txns",
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
    )
    op.add_column(
        "suggestions",
        sa.Column("payment_currency", sa.String(length=3), nullable=False, server_default="INR"),
    )
    op.add_column("suggestions", sa.Column("fx_rate_used", sa.String(length=32), nullable=True))
    op.add_column("suggestions", sa.Column("fx_rate_date", sa.String(length=16), nullable=True))
    op.add_column("suggestions", sa.Column("fx_source", sa.String(length=64), nullable=True))
    op.add_column(
        "allocations",
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
    )
    op.add_column("allocations", sa.Column("fx_rate_used", sa.String(length=32), nullable=True))
    op.add_column("allocations", sa.Column("fx_rate_date", sa.String(length=16), nullable=True))
    op.add_column("allocations", sa.Column("fx_source", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("allocations", "fx_source")
    op.drop_column("allocations", "fx_rate_date")
    op.drop_column("allocations", "fx_rate_used")
    op.drop_column("allocations", "currency")
    op.drop_column("suggestions", "fx_source")
    op.drop_column("suggestions", "fx_rate_date")
    op.drop_column("suggestions", "fx_rate_used")
    op.drop_column("suggestions", "payment_currency")
    op.drop_column("bank_txns", "currency")
    op.drop_column("invoices", "currency")
    op.drop_column("customers", "usual_currency")
    op.drop_table("fx_rates")
