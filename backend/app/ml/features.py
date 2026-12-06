from datetime import date

from app.models import Invoice

FEATURE_VERSION = "v1"

FEATURE_NAMES: list[str] = [
    "reference_score",
    "amount_fit",
    "payer_similarity",
    "date_score",
    "amount_ratio",
    "variance_pct",
    "num_invoices",
    "candidate_count",
    "max_days_overdue",
    "avg_days_overdue",
    "is_cross_currency",
    "is_currency_mismatch",
    "cust_prior_approvals",
]


def extract_feature_vector(
    signal_values: dict[str, float],
    payment_minor: int,
    matched_total_minor: int,
    invoices: list[Invoice],
    candidate_count: int,
    payment_currency: str,
    cust_usual_currency: str | None,
    cust_prior_approvals: int,
    today: date | None = None,
) -> dict[str, float]:
    ref_today = today or date.today()
    days_list = [max(0, (ref_today - inv.due_date).days) for inv in invoices]
    max_over = float(max(days_list)) if days_list else 0.0
    avg_over = float(sum(days_list) / len(days_list)) if days_list else 0.0

    ratio = min(2.0, payment_minor / matched_total_minor) if matched_total_minor > 0 else 0.0
    var_pct = (
        abs(payment_minor - matched_total_minor) / matched_total_minor
        if matched_total_minor > 0
        else 1.0
    )
    is_cross = (
        1.0 if any(inv.currency.upper() != payment_currency.upper() for inv in invoices) else 0.0
    )
    is_mismatch = (
        1.0
        if cust_usual_currency and payment_currency.upper() != cust_usual_currency.upper()
        else 0.0
    )

    return {
        "reference_score": float(signal_values.get("reference_match", 0.0)),
        "amount_fit": float(signal_values.get("amount_fit", 0.0)),
        "payer_similarity": float(signal_values.get("payer_similarity", 0.0)),
        "date_score": float(signal_values.get("date_history", 0.0)),
        "amount_ratio": round(ratio, 6),
        "variance_pct": round(var_pct, 6),
        "num_invoices": float(len(invoices)),
        "candidate_count": float(candidate_count),
        "max_days_overdue": max_over,
        "avg_days_overdue": round(avg_over, 4),
        "is_cross_currency": is_cross,
        "is_currency_mismatch": is_mismatch,
        "cust_prior_approvals": float(cust_prior_approvals),
    }


def vector_to_list(features: dict[str, float]) -> list[float]:
    return [float(features.get(name, 0.0)) for name in FEATURE_NAMES]
