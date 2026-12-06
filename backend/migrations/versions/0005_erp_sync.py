"""Add ERP sync_state, erp_outbox, and external_id columns

Revision ID: 0005_erp_sync
Revises: 0004_bank_feeds
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_erp_sync"
down_revision: str | Sequence[str] | None = "0004_bank_feeds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sync_state",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("cursor", sa.String(length=128), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("circuit_open_until", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connector"),
    )
    op.create_index("ix_sync_state_connector", "sync_state", ["connector"])

    op.create_table(
        "erp_outbox",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("allocation_id", sa.Integer(), nullable=False),
        sa.Column("txn_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("connector", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_reference", sa.String(length=128), nullable=True),
        sa.Column("voucher_xml", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["allocation_id"], ["allocations.id"]),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"]),
        sa.ForeignKeyConstraint(["txn_id"], ["bank_txns.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("allocation_id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_erp_outbox_allocation_id", "erp_outbox", ["allocation_id"])
    op.create_index("ix_erp_outbox_status", "erp_outbox", ["status"])

    op.add_column("customers", sa.Column("external_id", sa.String(length=128), nullable=True))
    op.add_column("invoices", sa.Column("external_id", sa.String(length=128), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "external_id")
    op.drop_column("customers", "external_id")
    op.drop_table("erp_outbox")
    op.drop_table("sync_state")

