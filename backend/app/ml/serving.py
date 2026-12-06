import hashlib
import json
import pickle
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings
from app.ml.features import FEATURE_NAMES, vector_to_list
from app.models import RankerModel


@dataclass
class RankerPrediction:
    final_confidence: float
    learned_confidence: float | None
    drift_detected: bool
    fallback_reason: str | None = None


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_drift(features: dict[str, float], stats: dict[str, dict[str, float]]) -> bool:
    for name in FEATURE_NAMES:
        bounds = stats.get(name)
        if not bounds:
            continue
        val = float(features.get(name, 0.0))
        if val < bounds["min"] or val > bounds["max"]:
            return True
    return False


def predict_with_active_model(
    db: Session,
    features: dict[str, float],
    rule_confidence: float,
    settings: Settings,
) -> RankerPrediction:
    model_row = (
        db.query(RankerModel)
        .filter(RankerModel.is_active.is_(True))
        .order_by(RankerModel.id.desc())
        .first()
    )
    if model_row is None:
        return RankerPrediction(
            final_confidence=rule_confidence,
            learned_confidence=None,
            drift_detected=False,
            fallback_reason="no_active_model",
        )

    if model_row.feature_version != settings.ml_feature_version:
        return RankerPrediction(
            final_confidence=rule_confidence,
            learned_confidence=None,
            drift_detected=False,
            fallback_reason="feature_version_mismatch",
        )

    artifact = Path(model_row.artifact_path)
    if not artifact.exists() or _file_sha256(artifact) != model_row.checksum:
        return RankerPrediction(
            final_confidence=rule_confidence,
            learned_confidence=None,
            drift_detected=False,
            fallback_reason="artifact_missing_or_corrupt",
        )

    try:
        with artifact.open("rb") as f:
            clf = pickle.load(f)  # noqa: S301
        prob = float(clf.predict_proba([vector_to_list(features)])[0][1])
        prob = round(max(0.0, min(1.0, prob)), 4)
    except Exception:
        return RankerPrediction(
            final_confidence=rule_confidence,
            learned_confidence=None,
            drift_detected=False,
            fallback_reason="inference_error",
        )

    stats = json.loads(model_row.feature_stats_json or "{}")
    drift = _check_drift(features, stats)

    if settings.ml_mode != "assist":
        return RankerPrediction(
            final_confidence=rule_confidence,
            learned_confidence=prob,
            drift_detected=drift,
        )

    # ASSIST mode: bounded adjustment (+/- 0.10) and never crosses HIGH threshold alone
    delta = max(
        -settings.ml_assist_max_delta, min(settings.ml_assist_max_delta, prob - rule_confidence)
    )
    adjusted = round(max(0.0, min(1.0, rule_confidence + delta)), 4)
    if rule_confidence < settings.high_confidence_threshold <= adjusted:
        adjusted = round(settings.high_confidence_threshold - 0.01, 4)

    return RankerPrediction(
        final_confidence=adjusted,
        learned_confidence=prob,
        drift_detected=drift,
    )
