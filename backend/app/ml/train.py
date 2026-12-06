import argparse
import hashlib
import json
import pickle
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, precision_score, recall_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.exceptions import ConflictError, ValidationDomainError
from app.ml.features import FEATURE_NAMES, FEATURE_VERSION, vector_to_list
from app.models import DecisionTrainingRow, RankerModel


def train_ranker_model(
    db: Session,
    settings: Settings,
    include_synthetic: bool = True,
    eval_doc_path: Path | None = None,
) -> RankerModel:
    query = db.query(DecisionTrainingRow).order_by(
        DecisionTrainingRow.created_at.asc(), DecisionTrainingRow.id.asc()
    )
    if not include_synthetic:
        query = query.filter(DecisionTrainingRow.is_synthetic.is_(False))
    rows = query.all()

    if len(rows) < 10:
        raise ValidationDomainError(
            f"Insufficient training rows ({len(rows)} < 10). Collect more decisions or generate synthetic history."
        )

    X = np.array([vector_to_list(json.loads(r.features_json)) for r in rows], dtype=float)
    y = np.array([r.label for r in rows], dtype=int)
    rule_scores = np.array([r.rule_confidence for r in rows], dtype=float)

    if len(np.unique(y)) < 2:
        raise ValidationDomainError(
            "Training data contains only a single class; cannot train ranker"
        )

    # Time-based train / validation split (oldest 75% train, newest 25% validation)
    split_idx = max(6, int(len(rows) * 0.75))
    X_train, X_val = X[:split_idx], X[split_idx:]
    y_train, y_val = y[:split_idx], y[split_idx:]
    rule_val = rule_scores[split_idx:]

    if len(np.unique(y_train)) < 2 or len(np.unique(y_val)) < 2:
        raise ValidationDomainError("Train or validation split has only one class")

    lr = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))
    lr.fit(X_train, y_train)
    lr_probs = lr.predict_proba(X_val)[:, 1]
    lr_brier = float(brier_score_loss(y_val, lr_probs))

    best_model = lr
    best_name = "logistic_regression"
    best_probs = lr_probs
    best_brier = lr_brier

    if len(X_train) >= 40:
        gb = HistGradientBoostingClassifier(max_depth=3, max_iter=80, random_state=42)
        gb.fit(X_train, y_train)
        gb_probs = gb.predict_proba(X_val)[:, 1]
        gb_brier = float(brier_score_loss(y_val, gb_probs))
        if gb_brier <= lr_brier - 0.01:
            best_model = gb
            best_name = "hist_gradient_boosting"
            best_probs = gb_probs
            best_brier = gb_brier

    # Probability calibration (skip on tiny datasets < 30 rows)
    cal_method = "uncalibrated"
    if len(X_train) >= 24:
        try:
            cal = CalibratedClassifierCV(best_model, method="sigmoid", cv=3)
            cal.fit(X_train, y_train)
            best_model = cal
            best_probs = cal.predict_proba(X_val)[:, 1]
            best_brier = float(brier_score_loss(y_val, best_probs))
            cal_method = "platt_sigmoid"
        except Exception:
            cal_method = "uncalibrated"

    preds = (best_probs >= 0.5).astype(int)
    val_precision = float(precision_score(y_val, preds, zero_division=0))
    val_recall = float(recall_score(y_val, preds, zero_division=0))
    baseline_brier = float(brier_score_loss(y_val, np.clip(rule_val, 0.0, 1.0)))

    prob_true, prob_pred = calibration_curve(y_val, best_probs, n_bins=min(5, len(y_val)))
    cal_curve = [
        {"pred": round(float(p), 4), "true": round(float(t), 4)}
        for p, t in zip(prob_pred, prob_true, strict=True)
    ]

    feature_stats = {
        name: {
            "min": round(float(np.min(X_train[:, i])), 4),
            "max": round(float(np.max(X_train[:, i])), 4),
            "mean": round(float(np.mean(X_train[:, i])), 4),
        }
        for i, name in enumerate(FEATURE_NAMES)
    }

    models_dir = Path(settings.ml_models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    version = datetime.now(UTC).strftime("v1-%Y%m%d%H%M%S-%f")
    artifact_path = models_dir / f"ranker_{version}.pkl"
    with artifact_path.open("wb") as f:
        pickle.dump(best_model, f)
    checksum = hashlib.sha256(artifact_path.read_bytes()).hexdigest()

    has_synthetic = any(r.is_synthetic for r in rows)
    window = f"{rows[0].created_at.date().isoformat()}..{rows[-1].created_at.date().isoformat()}"
    metrics = {
        "val_rows": int(len(y_val)),
        "val_precision": round(val_precision, 4),
        "val_recall": round(val_recall, 4),
        "brier_score": round(best_brier, 4),
        "baseline_brier_score": round(baseline_brier, 4),
        "calibration_curve": cal_curve,
    }

    if db.query(RankerModel).filter(RankerModel.version == version).first():
        raise ConflictError("CONCURRENT_TRAINING", "Model version collision; retry training")

    row = RankerModel(
        version=version,
        feature_version=FEATURE_VERSION,
        algorithm=best_name,
        calibration_method=cal_method,
        is_active=False,
        is_synthetic=has_synthetic,
        training_rows_count=len(rows),
        training_window=window,
        metrics_json=json.dumps(metrics),
        feature_stats_json=json.dumps(feature_stats),
        artifact_path=str(artifact_path),
        checksum=checksum,
    )
    db.add(row)
    db.commit()

    if eval_doc_path is not None:
        _write_evaluation_report(eval_doc_path, row, metrics)

    return row


def _write_evaluation_report(path: Path, model: RankerModel, metrics: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    caveat = (
        "**Caveat**: This evaluation was generated using **SYNTHETIC** decision history for demo purposes and must not be interpreted as real production accuracy."
        if model.is_synthetic
        else (
            "**Caveat**: Validation sample size is small; treat metrics as directional only."
            if metrics["val_rows"] < 30
            else "Evaluated on historical human decisions."
        )
    )
    lines = [
        "# Ranker Evaluation Report",
        "",
        f"- **Model Version**: `{model.version}`",
        f"- **Algorithm**: `{model.algorithm}`",
        f"- **Calibration**: `{model.calibration_method}`",
        f"- **Feature Version**: `{model.feature_version}`",
        f"- **Training Rows**: {model.training_rows_count} (`{model.training_window}`)",
        f"- **Synthetic Data**: `{model.is_synthetic}`",
        "",
        caveat,
        "",
        "## Validation Metrics (Time-Based Split)",
        "",
        "| Metric | Learned Ranker | Rule Baseline |",
        "| --- | --- | --- |",
        f"| Brier Score (lower is better) | {metrics['brier_score']} | {metrics['baseline_brier_score']} |",
        f"| Precision (approved as-is) | {metrics['val_precision']} | - |",
        f"| Recall (approved as-is) | {metrics['val_recall']} | - |",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train calibrated Remit ranker")
    parser.add_argument("--no-synthetic", action="store_true")
    parser.add_argument("--report", default="../docs/ranker-evaluation.md")
    args = parser.parse_args()

    settings = get_settings()
    with SessionLocal() as db:
        model = train_ranker_model(
            db,
            settings,
            include_synthetic=not args.no_synthetic,
            eval_doc_path=Path(args.report),
        )
        print(f"Trained {model.version} ({model.algorithm}): {model.metrics_json}")


if __name__ == "__main__":
    main()
