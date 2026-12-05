import difflib
import itertools
import json
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple


def identify_customer(
    payer_name: str, customers: List[Dict[str, Any]], threshold: float = 0.6
) -> Tuple[Optional[Dict[str, Any]], float]:
    """Fuzzy match payer_name against customer name and aliases using SequenceMatcher."""
    normalized_payer = (payer_name or "").strip().lower()
    if not normalized_payer:
        return None, 0.0

    best_customer: Optional[Dict[str, Any]] = None
    best_score = 0.0

    for cust in customers:
        candidates = [cust["name"]]
        raw_aliases = cust.get("aliases", "[]")
        if isinstance(raw_aliases, str):
            try:
                aliases = json.loads(raw_aliases)
            except json.JSONDecodeError:
                aliases = []
        else:
            aliases = raw_aliases or []
        candidates.extend(aliases)

        for cand in candidates:
            ratio = difflib.SequenceMatcher(
                None, normalized_payer, str(cand).strip().lower()
            ).ratio()
            if ratio > best_score:
                best_score = ratio
                best_customer = cust

    if best_score >= threshold and best_customer is not None:
        return best_customer, round(best_score, 4)
    return None, 0.0


def extract_invoice_refs(note: str) -> List[str]:
    """Extract invoice numbers like INV-1041 or 'inv 1041' (case-insensitive)."""
    if not note:
        return []
    matches = re.findall(r"inv[\s\-]*(\d+)", note, flags=re.IGNORECASE)
    seen = []
    for num in matches:
        normalized = f"INV-{num}"
        if normalized not in seen:
            seen.append(normalized)
    return seen


def route_confidence(confidence: float) -> str:
    if confidence >= 0.90:
        return "High"
    if confidence >= 0.60:
        return "Review"
    return "Unclear"


def variance_reason(variance: float, total: float) -> str:
    abs_var = abs(variance)
    if total > 0 and 0.015 <= (abs_var / total) <= 0.025:
        return "Possible 2% TDS"
    if abs_var < 1000:
        return "Possible bank charge"
    return "Unexplained variance, review needed"


def compute_date_score(combo: Tuple[Dict[str, Any], ...], today: date) -> float:
    """Higher when invoices are overdue (older due date = higher)."""
    scores: List[float] = []
    for inv in combo:
        due = date.fromisoformat(inv["due_date"])
        days_overdue = (today - due).days
        if days_overdue <= 0:
            scores.append(0.2)
        else:
            # Overdue invoices get 0.5 baseline + up to 0.5 based on age (30+ days = 1.0)
            scores.append(min(0.5 + 0.5 * (days_overdue / 30.0), 1.0))
    return sum(scores) / len(scores) if scores else 0.0


def match_transaction(
    txn: Dict[str, Any],
    customers: List[Dict[str, Any]],
    open_invoices: List[Dict[str, Any]],
    today: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    Deterministic AR payment matching engine.
    Returns top 3 suggestions sorted by exactness & confidence.
    """
    if today is None:
        today = date.today()

    payment_amount = float(txn["amount"])
    payer_name = txn.get("payer_name", "")
    note = txn.get("note", "") or ""

    matched_customer, payer_similarity = identify_customer(payer_name, customers, threshold=0.6)

    if matched_customer is not None:
        candidates = [
            inv for inv in open_invoices if inv["customer_id"] == matched_customer["id"]
        ]
    else:
        candidates = list(open_invoices)

    if not candidates or payment_amount <= 0:
        return []

    note_refs = set(extract_invoice_refs(note))
    max_combo_size = min(6, len(candidates))

    exact_matches: List[Dict[str, Any]] = []
    near_matches: List[Dict[str, Any]] = []

    tolerance = 0.05 * payment_amount

    for r in range(1, max_combo_size + 1):
        for combo in itertools.combinations(candidates, r):
            total = sum(float(inv["amount"]) for inv in combo)
            variance = total - payment_amount
            if abs(variance) > tolerance:
                continue

            combo_inv_nos = {inv["invoice_no"].upper() for inv in combo}
            matched_ref_count = len(combo_inv_nos & note_refs)
            reference_score = matched_ref_count / len(combo)

            amount_fit = max(0.0, min(1.0, 1.0 - (abs(variance) / total))) if total > 0 else 0.0
            date_score = compute_date_score(combo, today)

            confidence = (
                0.35 * reference_score
                + 0.35 * amount_fit
                + 0.15 * payer_similarity
                + 0.15 * date_score
            )
            confidence = round(max(0.0, min(1.0, confidence)), 4)

            reasons: List[str] = []
            if matched_customer is not None:
                reasons.append(
                    f"Payer matched '{matched_customer['name']}' ({int(round(payer_similarity * 100))}% similarity)"
                )
            else:
                reasons.append("Customer unknown — searched across all open invoices")

            if matched_ref_count > 0:
                matched_list = sorted(combo_inv_nos & note_refs)
                reasons.append(f"Invoice reference(s) found in note: {', '.join(matched_list)}")
            else:
                reasons.append("No invoice references found in payment note")

            if variance == 0:
                reasons.append("Exact amount match (₹0 variance)")
            else:
                var_type = "SHORT" if variance > 0 else "EXCESS"
                pct = (abs(variance) / total * 100) if total > 0 else 0.0
                v_reason = variance_reason(variance, total)
                reasons.append(
                    f"{var_type} payment of ₹{int(round(abs(variance))):,} ({pct:.2f}%): {v_reason}"
                )

            overdue_count = sum(
                1 for inv in combo if (today - date.fromisoformat(inv["due_date"])).days > 0
            )
            if overdue_count > 0:
                reasons.append(f"Includes {overdue_count} overdue invoice(s)")

            suggestion = {
                "invoice_ids": [inv["id"] for inv in combo],
                "invoice_nos": [inv["invoice_no"] for inv in combo],
                "total": round(total, 2),
                "variance": round(variance, 2),
                "confidence": confidence,
                "routing": route_confidence(confidence),
                "reasons": reasons,
                "is_exact": variance == 0,
            }

            if variance == 0:
                exact_matches.append(suggestion)
            else:
                near_matches.append(suggestion)

    # Check exact matches first, then near matches, each sorted by confidence desc
    exact_matches.sort(key=lambda s: (-s["confidence"], len(s["invoice_ids"])))
    near_matches.sort(key=lambda s: (-s["confidence"], abs(s["variance"]), len(s["invoice_ids"])))

    combined = exact_matches + near_matches
    return combined[:3]

