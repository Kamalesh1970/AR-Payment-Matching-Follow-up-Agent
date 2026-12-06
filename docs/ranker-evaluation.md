# Ranker Evaluation Report

- **Model Version**: `v1-20261206170601-884252`
- **Algorithm**: `logistic_regression`
- **Calibration**: `platt_sigmoid`
- **Feature Version**: `v1`
- **Training Rows**: 80 (`2026-09-17..2026-12-05`)
- **Synthetic Data**: `True`

**Caveat**: This evaluation was generated using **SYNTHETIC** decision history for demo purposes and must not be interpreted as real production accuracy.

## Validation Metrics (Time-Based Split)

| Metric | Learned Ranker | Rule Baseline |
| --- | --- | --- |
| Brier Score (lower is better) | 0.1991 | 0.3064 |
| Precision (approved as-is) | 0.75 | - |
| Recall (approved as-is) | 0.6 | - |
