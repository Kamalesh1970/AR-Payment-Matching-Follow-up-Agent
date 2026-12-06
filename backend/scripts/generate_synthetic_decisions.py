#!/usr/bin/env python3
"""Generate clearly-labelled SYNTHETIC decision training history for demo purposes."""

import json
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.ml.features import FEATURE_VERSION
from app.models import DecisionTrainingRow


def generate_synthetic_rows(db: Session, count: int = 80, seed: int = 42) -> int:
    rng = random.Random(seed)
    now = datetime.now(UTC)
    created = 0

    for idx in range(count):
        ref_score = rng.choice([0.0, 0.5, 1.0])
        amt_fit = rng.uniform(0.95, 1.0) if rng.random() > 0.3 else rng.uniform(0.75, 0.95)
        payer_sim = rng.uniform(0.7, 1.0) if rng.random() > 0.2 else rng.uniform(0.0, 0.4)
        date_score = rng.uniform(0.5, 1.0)

        features = {
            "reference_score": round(ref_score, 4),
            "amount_fit": round(amt_fit, 4),
            "payer_similarity": round(payer_sim, 4),
            "date_score": round(date_score, 4),
            "amount_ratio": round(rng.uniform(0.95, 1.02), 4),
            "variance_pct": round(1.0 - amt_fit, 4),
            "num_invoices": float(rng.randint(1, 4)),
            "candidate_count": float(rng.randint(2, 12)),
            "max_days_overdue": float(rng.randint(0, 45)),
            "avg_days_overdue": float(rng.randint(0, 30)),
            "is_cross_currency": float(rng.choice([0, 0, 0, 1])),
            "is_currency_mismatch": 0.0,
            "cust_prior_approvals": float(rng.randint(0, 10)),
        }
        rule_conf = round(
            0.35 * ref_score + 0.35 * amt_fit + 0.15 * payer_sim + 0.15 * date_score, 4
        )
        # Positive when strong ref + amount fit + payer match
        prob_approve = 0.92 if (ref_score >= 0.5 and amt_fit > 0.95 and payer_sim > 0.6) else 0.15
        label = 1 if rng.random() < prob_approve else 0
        decision = "approved_as_is" if label == 1 else rng.choice(["approved_edited", "rejected"])

        db.add(
            DecisionTrainingRow(
                decision=decision,
                label=label,
                is_synthetic=True,
                feature_version=FEATURE_VERSION,
                features_json=json.dumps(features),
                rule_confidence=rule_conf,
                created_at=now - timedelta(days=count - idx),
            )
        )
        created += 1

    db.commit()
    return created


def main() -> None:
    with SessionLocal() as db:
        n = generate_synthetic_rows(db)
        print(f"Generated {n} SYNTHETIC decision training rows.")


if __name__ == "__main__":
    main()
