import itertools
from dataclasses import dataclass

from app.config import Settings
from app.models import Invoice


@dataclass
class SolverSubset:
    invoices: list[Invoice]
    matched_total_paise: int
    cap_hit: bool
    is_partial_fallback: bool = False


def _tolerance_paise(payment_paise: int, settings: Settings) -> int:
    return max(
        settings.match_tolerance_abs_paise,
        int(abs(payment_paise) * settings.match_tolerance_pct),
    )


def _solve_combinations(
    candidates: list[Invoice],
    payment_paise: int,
    tolerance: int,
    max_combo: int,
) -> list[SolverSubset]:
    results: list[SolverSubset] = []
    upper = min(max_combo, len(candidates))
    for r in range(1, upper + 1):
        for combo in itertools.combinations(candidates, r):
            total = sum(inv.outstanding_paise for inv in combo)
            if abs(payment_paise - total) <= tolerance:
                results.append(
                    SolverSubset(invoices=list(combo), matched_total_paise=total, cap_hit=False)
                )
    return results


def _solve_dp(
    candidates: list[Invoice],
    payment_paise: int,
    tolerance: int,
    settings: Settings,
) -> list[SolverSubset]:
    bucket = max(1, settings.dp_bucket_paise)
    target_b = payment_paise // bucket
    tol_b = (tolerance // bucket) + 1
    max_b = target_b + tol_b

    # Map bucket_sum -> list of index tuples (capped per bucket to stay fast)
    dp: dict[int, list[tuple[int, ...]]] = {0: [()]}
    positive_cands = [(idx, inv) for idx, inv in enumerate(candidates) if inv.outstanding_paise > 0]

    for idx, inv in positive_cands:
        amt_b = inv.outstanding_paise // bucket
        if amt_b > max_b:
            continue
        updates: dict[int, list[tuple[int, ...]]] = {}
        for cur_sum, combos in dp.items():
            nxt_sum = cur_sum + amt_b
            if nxt_sum > max_b:
                continue
            for combo in combos:
                if len(combo) >= settings.max_combo_size:
                    continue
                bucket_list = updates.setdefault(nxt_sum, [])
                if len(bucket_list) < 5:
                    bucket_list.append((*combo, idx))
        for k, v in updates.items():
            existing = dp.setdefault(k, [])
            for item in v:
                if len(existing) < 5:
                    existing.append(item)

    results: list[SolverSubset] = []
    seen_sets: set[tuple[int, ...]] = set()
    for b_sum, combos in dp.items():
        if b_sum == 0 or abs(b_sum - target_b) > tol_b:
            continue
        for combo_idx in combos:
            if combo_idx in seen_sets:
                continue
            seen_sets.add(combo_idx)
            invs = [candidates[i] for i in combo_idx]
            total = sum(inv.outstanding_paise for inv in invs)
            if abs(payment_paise - total) <= tolerance:
                results.append(SolverSubset(invoices=invs, matched_total_paise=total, cap_hit=True))
    return results


def find_candidate_subsets(
    candidates: list[Invoice],
    payment_paise: int,
    settings: Settings,
    candidate_cap_hit: bool = False,
) -> list[SolverSubset]:
    if payment_paise <= 0 or not candidates:
        return []

    tolerance = _tolerance_paise(payment_paise, settings)
    if len(candidates) <= 15:
        subsets = _solve_combinations(candidates, payment_paise, tolerance, settings.max_combo_size)
        for s in subsets:
            s.cap_hit = candidate_cap_hit
    else:
        subsets = _solve_dp(candidates, payment_paise, tolerance, settings)

    # Partial payment fallback when payment is smaller than every single positive open invoice
    if not subsets:
        positives = [inv for inv in candidates if inv.outstanding_paise > 0]
        if positives and payment_paise < min(inv.outstanding_paise for inv in positives):
            oldest = min(positives, key=lambda inv: (inv.due_date, inv.id))
            subsets.append(
                SolverSubset(
                    invoices=[oldest],
                    matched_total_paise=oldest.outstanding_paise,
                    cap_hit=candidate_cap_hit,
                    is_partial_fallback=True,
                )
            )

    return subsets
