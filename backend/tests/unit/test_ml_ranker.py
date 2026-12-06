import pytest

from app.config import Settings
from app.exceptions import ValidationDomainError
from app.ml.features import FEATURE_VERSION
from app.ml.serving import predict_with_active_model
from app.ml.train import train_ranker_model
from app.models import DecisionTrainingRow
from scripts.generate_synthetic_decisions import generate_synthetic_rows


def test_cold_start_and_single_class_rejected(db_session) -> None:
    settings = Settings(ml_models_dir="/tmp/remit_test_models_1")
    with pytest.raises(ValidationDomainError, match="Insufficient training rows"):
        train_ranker_model(db_session, settings)

    for _i in range(12):
        db_session.add(
            DecisionTrainingRow(
                decision="approved_as_is",
                label=1,
                is_synthetic=True,
                feature_version=FEATURE_VERSION,
                features_json='{"reference_score": 1.0}',
                rule_confidence=0.9,
            )
        )
    db_session.commit()
    with pytest.raises(ValidationDomainError, match="single class"):
        train_ranker_model(db_session, settings)


def test_train_shadow_assist_drift_and_mismatch(db_session, tmp_path) -> None:
    settings = Settings(ml_models_dir=str(tmp_path / "models"), ml_mode="shadow")
    generate_synthetic_rows(db_session, count=60, seed=7)
    eval_path = tmp_path / "ranker-evaluation.md"
    model = train_ranker_model(
        db_session, settings, include_synthetic=True, eval_doc_path=eval_path
    )
    assert model.is_synthetic is True
    assert eval_path.exists()
    assert "SYNTHETIC" in eval_path.read_text(encoding="utf-8")

    # Inactive model -> fallback
    pred_inactive = predict_with_active_model(
        db_session, {"reference_score": 1.0, "amount_fit": 1.0}, 0.85, settings
    )
    assert pred_inactive.learned_confidence is None
    assert pred_inactive.final_confidence == 0.85

    # Activate model -> shadow mode keeps rule_confidence
    model.is_active = True
    db_session.commit()

    pred_shadow = predict_with_active_model(
        db_session,
        {"reference_score": 1.0, "amount_fit": 1.0, "payer_similarity": 1.0},
        0.85,
        settings,
    )
    assert pred_shadow.learned_confidence is not None
    assert pred_shadow.final_confidence == 0.85

    # Assist mode: bounded +/-0.10 and never crosses 0.90 HIGH threshold alone
    assist_settings = Settings(
        ml_models_dir=str(tmp_path / "models"), ml_mode="assist", high_confidence_threshold=0.90
    )
    pred_assist = predict_with_active_model(
        db_session,
        {"reference_score": 1.0, "amount_fit": 1.0, "payer_similarity": 1.0},
        0.86,
        assist_settings,
    )
    assert pred_assist.final_confidence < 0.90
    assert abs(pred_assist.final_confidence - 0.86) <= 0.10

    # Drift detection when feature outside training range
    pred_drift = predict_with_active_model(db_session, {"max_days_overdue": 9999.0}, 0.70, settings)
    assert pred_drift.drift_detected is True

    # Feature version mismatch -> fallback to rules-only
    mismatch_settings = Settings(ml_models_dir=str(tmp_path / "models"), ml_feature_version="v99")
    pred_mismatch = predict_with_active_model(db_session, {}, 0.70, mismatch_settings)
    assert pred_mismatch.learned_confidence is None
    assert pred_mismatch.fallback_reason == "feature_version_mismatch"
