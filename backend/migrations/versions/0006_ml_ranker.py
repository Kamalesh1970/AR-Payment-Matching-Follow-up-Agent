"""Add ML ranker tables and suggestion learned_confidence columns

Revision ID: 0006_ml_ranker
Revises: 0005_erp_sync
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_ml_ranker"
down_revision: str | Sequence[str] | None = "0005_erp_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "decision_training_rows",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("suggestion_id", sa.Integer(), nullable=True),
        sa.Column("txn_id", sa.Integer(), nullable=True),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("label", sa.Integer(), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False),
        sa.Column("feature_version", sa.String(length=16), nullable=False),
        sa.Column("features_json", sa.Text(), nullable=False),
        sa.Column("rule_confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["suggestion_id"], ["suggestions.id"]),
        sa.ForeignKeyConstraint(["txn_id"], ["bank_txns.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_decision_training_rows_suggestion_id", "decision_training_rows", ["suggestion_id"]
    )

    op.create_table(
        "ranker_models",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("feature_version", sa.String(length=16), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("calibration_method", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False),
        sa.Column("training_rows_count", sa.Integer(), nullable=False),
        sa.Column("training_window", sa.String(length=128), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False),
        sa.Column("feature_stats_json", sa.Text(), nullable=False),
        sa.Column("artifact_path", sa.String(length=255), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version"),
    )
    op.create_index("ix_ranker_models_is_active", "ranker_models", ["is_active"])

    op.add_column("suggestions", sa.Column("rule_confidence", sa.Float(), nullable=True))
    op.add_column("suggestions", sa.Column("learned_confidence", sa.Float(), nullable=True))
    op.add_column(
        "suggestions",
        sa.Column("drift_detected", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("suggestions", "drift_detected")
    op.drop_column("suggestions", "learned_confidence")
    op.drop_column("suggestions", "rule_confidence")
    op.drop_table("ranker_models")
    op.drop_table("decision_training_rows")
