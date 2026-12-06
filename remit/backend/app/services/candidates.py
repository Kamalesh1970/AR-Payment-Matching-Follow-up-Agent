import json
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.config import Settings
from app.models import Customer, Invoice
from app.services.normalizer import normalize_payer_name


@dataclass
class CustomerMatch:
    customer: Customer | None
    similarity: float
    is_ambiguous: bool
    matched_via: str


def identify_customer(
    payer_name: str,
    payer_account: str | None,
    customers: list[Customer],
    settings: Settings,
) -> CustomerMatch:
    if payer_account:
        acct_norm = payer_account.strip().upper()
        for cust in customers:
            accounts = [a.strip().upper() for a in json.loads(cust.bank_accounts_json)]
            if acct_norm in accounts:
                return CustomerMatch(
                    customer=cust,
                    similarity=1.0,
                    is_ambiguous=False,
                    matched_via="bank_account",
                )

    norm_payer = normalize_payer_name(payer_name)
    if not norm_payer:
        return CustomerMatch(customer=None, similarity=0.0, is_ambiguous=False, matched_via="none")

    scored: list[tuple[float, Customer]] = []
    for cust in customers:
        names = [cust.name, *json.loads(cust.aliases_json)]
        best = max(
            (fuzz.token_sort_ratio(norm_payer, normalize_payer_name(n)) for n in names if n),
            default=0.0,
        )
        scored.append((float(best), cust))

    scored.sort(key=lambda x: -x[0])
    if not scored or scored[0][0] < settings.customer_match_threshold:
        return CustomerMatch(customer=None, similarity=0.0, is_ambiguous=False, matched_via="none")

    top_score, top_cust = scored[0]
    is_ambiguous = (
        len(scored) > 1
        and scored[1][0] >= settings.customer_match_threshold
        and (top_score - scored[1][0]) <= settings.customer_ambiguity_gap
    )
    return CustomerMatch(
        customer=top_cust if not is_ambiguous else None,
        similarity=round(top_score / 100.0, 4),
        is_ambiguous=is_ambiguous,
        matched_via="fuzzy_name",
    )


def select_candidates(
    customer_match: CustomerMatch,
    open_invoices: list[Invoice],
    settings: Settings,
) -> tuple[list[Invoice], bool, bool]:
    if customer_match.customer is not None and not customer_match.is_ambiguous:
        scoped = [inv for inv in open_invoices if inv.customer_id == customer_match.customer.id]
        widened = False
    else:
        scoped = list(open_invoices)
        widened = True

    scoped.sort(key=lambda inv: (inv.due_date, inv.id))
    cap_hit = len(scoped) > settings.max_candidates
    return scoped[: settings.max_candidates], widened, cap_hit

