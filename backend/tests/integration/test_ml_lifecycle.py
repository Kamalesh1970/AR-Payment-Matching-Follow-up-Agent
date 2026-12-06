from app.config import Settings
from app.ml.train import train_ranker_model
from app.models import DecisionTrainingRow
from scripts.generate_synthetic_decisions import generate_synthetic_rows


def test_ml_activate_rollback_and_decision_logging(client_and_db, admin_headers, tmp_path) -> None:
    client, TestingSession = client_and_db

    with TestingSession() as db:
        generate_synthetic_rows(db, count=80, seed=42)
        settings = Settings(ml_models_dir=str(tmp_path / "models"), ml_min_val_precision=0.50)
        m = train_ranker_model(db, settings, include_synthetic=True)
        model_id = m.id

    r_act = client.post(f"/api/v1/models/{model_id}/activate", headers=admin_headers)
    assert r_act.status_code == 200
    assert r_act.json()["status"] == "activated"

    # Match and approve a txn -> logs DecisionTrainingRow and serves learned_confidence in shadow mode
    client.post("/api/v1/match-all", headers=admin_headers)
    t = client.get("/api/v1/transactions?q=UTR-1008", headers=admin_headers).json()["items"][0]
    sugg = t["best_suggestion"]
    assert sugg["rule_confidence"] is not None
    assert sugg["learned_confidence"] is not None

    client.post(f"/api/v1/suggestions/{sugg['id']}/approve", headers=admin_headers)
    with TestingSession() as db:
        real_rows = (
            db.query(DecisionTrainingRow).filter(DecisionTrainingRow.is_synthetic.is_(False)).all()
        )
        assert len(real_rows) == 1
        assert real_rows[0].decision == "approved_as_is"

    r_rb = client.post(f"/api/v1/models/{model_id}/rollback", headers=admin_headers)
    assert r_rb.status_code == 200
    assert r_rb.json()["status"] == "rolled_back"
