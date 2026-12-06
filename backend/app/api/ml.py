import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import NotFoundError, ValidationDomainError
from app.models import RankerModel, User
from app.services.audit import record_audit

router = APIRouter(prefix="/models", tags=["ml"])


@router.get("", response_model=dict)
def list_models(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_roles("VIEWER", "ANALYST", "APPROVER", "ADMIN")),
) -> dict:
    rows = db.query(RankerModel).order_by(RankerModel.id.desc()).all()
    return {
        "ml_mode": settings.ml_mode,
        "feature_version": settings.ml_feature_version,
        "models": [
            {
                "id": m.id,
                "version": m.version,
                "feature_version": m.feature_version,
                "algorithm": m.algorithm,
                "calibration_method": m.calibration_method,
                "is_active": m.is_active,
                "is_synthetic": m.is_synthetic,
                "training_rows_count": m.training_rows_count,
                "training_window": m.training_window,
                "metrics": json.loads(m.metrics_json),
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ],
    }


@router.post("/{model_id}/activate", response_model=dict)
def activate_model(
    model_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    admin: User = Depends(require_roles("ADMIN")),
) -> dict:
    m = db.query(RankerModel).filter(RankerModel.id == model_id).first()
    if m is None:
        raise NotFoundError("RankerModel", model_id)

    metrics = json.loads(m.metrics_json)
    if m.training_rows_count < settings.ml_min_training_rows:
        raise ValidationDomainError(
            f"Model has {m.training_rows_count} rows; minimum {settings.ml_min_training_rows} required"
        )
    if metrics.get("val_precision", 0.0) < settings.ml_min_val_precision:
        raise ValidationDomainError(
            f"Model validation precision {metrics.get('val_precision')} below {settings.ml_min_val_precision}"
        )

    db.query(RankerModel).update({"is_active": False}, synchronize_session=False)
    m.is_active = True
    record_audit(
        db,
        action="ACTIVATE_MODEL",
        entity_type="ranker_model",
        entity_id=m.id,
        after={"version": m.version, "is_synthetic": m.is_synthetic},
        actor=actor_label(admin),
    )
    db.commit()
    return {"status": "activated", "version": m.version, "mode": settings.ml_mode}


@router.post("/{model_id}/rollback", response_model=dict)
def rollback_model(
    model_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> dict:
    m = db.query(RankerModel).filter(RankerModel.id == model_id).first()
    if m is None:
        raise NotFoundError("RankerModel", model_id)
    m.is_active = False
    record_audit(
        db,
        action="ROLLBACK_MODEL",
        entity_type="ranker_model",
        entity_id=m.id,
        after={"version": m.version},
        actor=actor_label(admin),
    )
    db.commit()
    return {"status": "rolled_back", "version": m.version}
