from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DecisionTrainingRow(Base):
    __tablename__ = "decision_training_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    suggestion_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("suggestions.id"), nullable=True, index=True
    )
    txn_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("bank_txns.id"), nullable=True)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    label: Mapped[int] = mapped_column(Integer, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feature_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1")
    features_json: Mapped[str] = mapped_column(Text, nullable=False)
    rule_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class RankerModel(Base):
    __tablename__ = "ranker_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    feature_version: Mapped[str] = mapped_column(String(16), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    calibration_method: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    training_rows_count: Mapped[int] = mapped_column(Integer, nullable=False)
    training_window: Mapped[str] = mapped_column(String(128), nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    feature_stats_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
