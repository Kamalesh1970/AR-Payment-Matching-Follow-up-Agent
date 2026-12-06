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


def _tolerance_paise(payment_paise: int, settings: Settings, extra_spread_pct: float = 0.0) -> int:
    pct = settings.match_tolerance_pct + extra_spread_pct
    return max(
        settings.match_tolerance_abs_paise,
        int(abs(payment_paise) * pct),
    )


def _solve_combinations(
    candidates: list[Invoice],
    payment_paise: int,
    tolerance: int,
    max_combo: int,
    amount_map: dict[int, int] | None = None,
) -> list[SolverSubset]:
    results: list[SolverSubset] = []
    upper = min(max_combo, len(candidates))
    for r in range(1, upper + 1):
        for combo in itertools.combinations(candidates, r):
            total = sum(
                amount_map[inv.id] if amount_map else inv.outstanding_paise for inv in combo
            )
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
    amount_map: dict[int, int] | None = None,
) -> list[SolverSubset]:
    bucket = max(1, settings.dp_bucket_paise)
    target_b = payment_paise // bucket
    tol_b = (tolerance // bucket) + 1
    max_b = target_b + tol_b

    dp: dict[int, list[tuple[int, ...]]] = {0: [()]}
    positive_cands = [
        (idx, inv, amount_map[inv.id] if amount_map else inv.outstanding_paise)
        for idx, inv in enumerate(candidates)
        if (amount_map[inv.id] if amount_map else inv.outstanding_paise) > 0
    ]

    for idx, _inv, amt_val in positive_cands:
        amt_b = amt_val // bucket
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
            total = sum(amount_map[inv.id] if amount_map else inv.outstanding_paise for inv in invs)
            if abs(payment_paise - total) <= tolerance:
                results.append(SolverSubset(invoices=invs, matched_total_paise=total, cap_hit=True))
    return results


def find_candidate_subsets(
    candidates: list[Invoice],
    payment_paise: int,
    settings: Settings,
    candidate_cap_hit: bool = False,
    amount_map: dict[int, int] | None = None,
    extra_spread_pct: float = 0.0,
) -> list[SolverSubset]:
    if payment_paise <= 0 or not candidates:
        return []

    tolerance = _tolerance_paise(payment_paise, settings, extra_spread_pct=extra_spread_pct)
    if len(candidates) <= 15:
        subsets = _solve_combinations(
            candidates, payment_paise, tolerance, settings.max_combo_size, amount_map=amount_map
        )
        for s in subsets:
            s.cap_hit = candidate_cap_hit
    else:
        subsets = _solve_dp(candidates, payment_paise, tolerance, settings, amount_map=amount_map)

    if not subsets:
        positives = [
            inv
            for inv in candidates
            if (amount_map[inv.id] if amount_map else inv.outstanding_paise) > 0
        ]
        if positives:
            min_amt = min(
                amount_map[inv.id] if amount_map else inv.outstanding_paise for inv in positives
            )
            if payment_paise < min_amt:
                oldest = min(positives, key=lambda inv: (inv.due_date, inv.id))
                oldest_amt = amount_map[oldest.id] if amount_map else oldest.outstanding_paise
                subsets.append(
                    SolverSubset(
                        invoices=[oldest],
                        matched_total_paise=oldest_amt,
                        cap_hit=candidate_cap_hit,
                        is_partial_fallback=True,
                    )
                )

    return subsets
