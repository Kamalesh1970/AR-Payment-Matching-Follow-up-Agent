from dataclasses import dataclass
from datetime import date

from app.config import Settings
from app.models import Invoice
from app.services.candidates import CustomerMatch
from app.services.solver import SolverSubset
from app.services.variance import VarianceAnalysis, classify_variance


@dataclass
class ReasonSignal:
    signal: str
    value: float
    contribution: float
    detail: str


@dataclass
class ScoredSuggestion:
    subset: SolverSubset
    variance: VarianceAnalysis
    confidence: float
    routing: str
    reasons: list[ReasonSignal]


def determine_routing(confidence: float, settings: Settings) -> str:
    if confidence >= settings.high_confidence_threshold:
        return "HIGH"
    if confidence >= settings.review_confidence_threshold:
        return "REVIEW"
    return "UNCLEAR"


def _compute_date_score(invoices: list[Invoice], txn_date: date, today: date) -> tuple[float, str]:
    scores: list[float] = []
    notes: list[str] = []
    for inv in invoices:
        if txn_date < inv.issue_date:
            scores.append(0.1)
            notes.append(f"{inv.invoice_no} paid before issue date")
            continue
        days_overdue = (today - inv.due_date).days
        if days_overdue <= 0:
            scores.append(0.25)
        else:
            scores.append(min(0.65 + 0.35 * (days_overdue / 30.0), 1.0))

    if txn_date > today:
        notes.append("Future-dated payment")
        return 0.1, "; ".join(notes)

    avg = sum(scores) / len(scores) if scores else 0.0
    if not notes:
        overdue_cnt = sum(1 for inv in invoices if (today - inv.due_date).days > 0)
        notes.append(f"{overdue_cnt}/{len(invoices)} invoice(s) overdue")
    return round(avg, 4), "; ".join(notes)


def score_subsets(
    subsets: list[SolverSubset],
    payment_paise: int,
    txn_date: date,
    extracted_refs: list[str],
    all_invoice_nos: set[str],
    customer_match: CustomerMatch,
    widened_to_all: bool,
    settings: Settings,
    today: date | None = None,
    payment_currency: str = "INR",
    fx_quote_detail: str | None = None,
) -> list[ScoredSuggestion]:
    ref_today = today or date.today()
    ref_set = {r.upper() for r in extracted_refs}
    unknown_refs = sorted(ref_set - all_invoice_nos)
    scored: list[ScoredSuggestion] = []

    for sub in subsets:
        is_cross = any(inv.currency != payment_currency for inv in sub.invoices)
        variance = classify_variance(
            payment_paise, sub.matched_total_paise, settings, is_cross_currency=is_cross
        )
        inv_nos = {inv.invoice_no.upper() for inv in sub.invoices}
        matched_refs = sorted(inv_nos & ref_set)

        ref_score = len(matched_refs) / len(sub.invoices)
        ref_contrib = round(settings.weight_reference * ref_score, 4)

        if sub.matched_total_paise > 0:
            amt_fit = max(0.0, 1.0 - abs(variance.variance_paise) / sub.matched_total_paise)
        else:
            amt_fit = 0.0
        amt_contrib = round(settings.weight_amount * amt_fit, 4)

        payer_sim = customer_match.similarity if not widened_to_all else 0.0
        payer_contrib = round(settings.weight_payer * payer_sim, 4)

        date_val, date_detail = _compute_date_score(sub.invoices, txn_date, ref_today)
        date_contrib = round(settings.weight_date * date_val, 4)

        confidence = round(
            max(0.0, min(1.0, ref_contrib + amt_contrib + payer_contrib + date_contrib)), 4
        )

        if sub.is_partial_fallback:
            confidence = min(confidence, settings.high_confidence_threshold - 0.15)
        if widened_to_all:
            confidence = min(confidence, settings.high_confidence_threshold - 0.15)

        reasons = [
            ReasonSignal(
                signal="reference_match",
                value=round(ref_score, 4),
                contribution=ref_contrib,
                detail=(
                    f"Matched refs: {', '.join(matched_refs)}"
                    if matched_refs
                    else "No invoice references in note"
                ),
            ),
            ReasonSignal(
                signal="amount_fit",
                value=round(amt_fit, 4),
                contribution=amt_contrib,
                detail=f"{variance.variance_type}: {variance.reason}",
            ),
            ReasonSignal(
                signal="payer_similarity",
                value=round(payer_sim, 4),
                contribution=payer_contrib,
                detail=(
                    f"Matched {customer_match.customer.name} via {customer_match.matched_via}"
                    if customer_match.customer and not widened_to_all
                    else "Customer unknown or ambiguous; searched all open invoices"
                ),
            ),
            ReasonSignal(
                signal="date_history",
                value=round(date_val, 4),
                contribution=date_contrib,
                detail=date_detail,
            ),
        ]

        if unknown_refs:
            reasons.append(
                ReasonSignal(
                    signal="unknown_reference",
                    value=0.0,
                    contribution=0.0,
                    detail=f"Note references unknown invoice(s): {', '.join(unknown_refs)}",
                )
            )
        if sub.cap_hit:
            reasons.append(
                ReasonSignal(
                    signal="solver_cap",
                    value=0.0,
                    contribution=0.0,
                    detail="Candidate or combination cap reached; search bounded",
                )
            )
        if is_cross and fx_quote_detail:
            reasons.append(
                ReasonSignal(
                    signal="fx_conversion",
                    value=1.0,
                    contribution=0.0,
                    detail=fx_quote_detail,
                )
            )
        if (
            customer_match.customer is not None
            and payment_currency.upper() != customer_match.customer.usual_currency.upper()
        ):
            confidence = round(max(0.0, confidence - settings.currency_mismatch_penalty), 4)
            reasons.append(
                ReasonSignal(
                    signal="currency_mismatch",
                    value=0.0,
                    contribution=-settings.currency_mismatch_penalty,
                    detail=f"Payment in {payment_currency}, customer usual currency is {customer_match.customer.usual_currency}",
                )
            )

        scored.append(
            ScoredSuggestion(
                subset=sub,
                variance=variance,
                confidence=confidence,
                routing=determine_routing(confidence, settings),
                reasons=reasons,
            )
        )

    scored.sort(
        key=lambda s: (-s.confidence, abs(s.variance.variance_paise), len(s.subset.invoices))
    )
    top3 = scored[:3]

    # Penalise ambiguity when top two alternatives are nearly tied
    if (
        len(top3) >= 2
        and (top3[0].confidence - top3[1].confidence) <= settings.ambiguity_gap_threshold
    ):
        if top3[0].confidence >= settings.high_confidence_threshold:
            top3[0].confidence = round(settings.high_confidence_threshold - 0.01, 4)
        top3[0].routing = determine_routing(top3[0].confidence, settings)
        top3[0].reasons.append(
            ReasonSignal(
                signal="ambiguity_penalty",
                value=round(top3[0].confidence - top3[1].confidence, 4),
                contribution=0.0,
                detail="Top alternatives have similar scores; routed to Review",
            )
        )

    return top3
