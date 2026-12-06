"""Add feed_events table and bank_txns.parent_txn_id

Revision ID: 0004_bank_feeds
Revises: 0003_multi_currency
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_bank_feeds"
down_revision: str | Sequence[str] | None = "0003_multi_currency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "feed_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("event_timestamp", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("result_summary_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "idempotency_key", name="uq_feed_provider_idemp"),
    )
    op.create_index("ix_feed_events_provider_id", "feed_events", ["provider_id"])
    op.create_index("ix_feed_events_status", "feed_events", ["status"])

    op.add_column("bank_txns", sa.Column("parent_txn_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("bank_txns", "parent_txn_id")
    op.drop_table("feed_events")

