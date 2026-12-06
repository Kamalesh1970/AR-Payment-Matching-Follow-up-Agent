import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ConflictError, NotFoundError
from app.ml.features import extract_feature_vector
from app.ml.serving import predict_with_active_model
from app.models import BankTxn, Customer, Invoice, Suggestion
from app.services.audit import record_audit
from app.services.candidates import identify_customer, select_candidates
from app.services.currency import convert_minor_amount
from app.services.extractor import get_extractor
from app.services.fx import ManualRateProvider, RateQuote
from app.services.scoring import determine_routing, score_subsets
from app.services.solver import find_candidate_subsets


def run_match_for_txn(
    db: Session, txn_id: int, settings: Settings, actor: str = "finance_user"
) -> list[Suggestion]:
    txn = db.query(BankTxn).filter(BankTxn.id == txn_id).first()
    if txn is None:
        raise NotFoundError("BankTxn", txn_id)
    if txn.status == "approved":
        raise ConflictError("ALREADY_APPROVED", "Transaction is already approved")

    db.query(Suggestion).filter(
        Suggestion.txn_id == txn_id, Suggestion.status.in_(["pending", "stale"])
    ).delete(synchronize_session=False)

    now_iso = datetime.now(UTC).isoformat(timespec="seconds")

    if txn.amount_paise <= 0:
        txn.status = "unapplied"
        txn.matched_at = now_iso
        record_audit(
            db,
            action="RUN_MATCH",
            entity_type="bank_txn",
            entity_id=txn.id,
            after={"status": "unapplied", "reason": "Non-positive amount (refund/reversal)"},
            actor=actor,
        )
        db.commit()
        return []

    customers = db.query(Customer).all()
    all_invoices = db.query(Invoice).all()
    open_invoices = [inv for inv in all_invoices if inv.status in ("open", "partial")]
    all_invoice_nos = {inv.invoice_no.upper() for inv in all_invoices}

    extractor = get_extractor(settings)
    extraction = extractor.extract(txn.note, all_invoice_nos)

    customer_match = identify_customer(txn.payer_name, txn.payer_account, customers, settings)
    candidates, widened, cap_hit = select_candidates(customer_match, open_invoices, settings)

    # Prefer same-currency candidates first; convert cross-currency via RateProvider
    rate_provider = ManualRateProvider(db, settings)
    convertible_candidates: list[Invoice] = []
    amount_map: dict[int, int] = {}
    quotes_used: dict[str, RateQuote] = {}
    missing_fx_currencies: set[str] = set()

    for inv in candidates:
        if inv.currency.upper() == txn.currency.upper():
            convertible_candidates.append(inv)
            amount_map[inv.id] = inv.outstanding_paise
        else:
            quote = rate_provider.get_rate(inv.currency, txn.currency, txn.txn_date)
            if quote is None:
                missing_fx_currencies.add(f"{inv.currency}->{txn.currency}")
                continue
            converted = convert_minor_amount(
                inv.outstanding_paise, inv.currency, txn.currency, quote.rate
            )
            convertible_candidates.append(inv)
            amount_map[inv.id] = converted
            quotes_used[inv.currency.upper()] = quote

    if not convertible_candidates and missing_fx_currencies:
        txn.status = "unapplied"
        txn.matched_at = now_iso
        record_audit(
            db,
            action="RUN_MATCH",
            entity_type="bank_txn",
            entity_id=txn.id,
            after={
                "status": "unapplied",
                "routing": "UNCLEAR",
                "reason": f"Missing or stale FX rate for {', '.join(sorted(missing_fx_currencies))}",
            },
            actor=actor,
        )
        db.commit()
        return []

    has_cross = any(inv.currency.upper() != txn.currency.upper() for inv in convertible_candidates)
    subsets = find_candidate_subsets(
        convertible_candidates,
        txn.amount_paise,
        settings,
        cap_hit,
        amount_map=amount_map,
        extra_spread_pct=settings.fx_spread_pct if has_cross else 0.0,
    )

    fx_detail = None
    if quotes_used:
        parts = [
            f"{q.base_currency}->{q.quote_currency} @ {q.rate} ({q.as_of_date.isoformat()}, {q.source})"
            for q in quotes_used.values()
        ]
        fx_detail = "; ".join(parts)

    scored = score_subsets(
        subsets=subsets,
        payment_paise=txn.amount_paise,
        txn_date=txn.txn_date,
        extracted_refs=extraction.invoice_refs,
        all_invoice_nos=all_invoice_nos,
        customer_match=customer_match,
        widened_to_all=widened,
        settings=settings,
        payment_currency=txn.currency,
        fx_quote_detail=fx_detail,
    )

    created: list[Suggestion] = []
    cust_prior = 0
    if customer_match.customer is not None:
        cust_prior = (
            db.query(BankTxn)
            .filter(
                BankTxn.payer_name == customer_match.customer.name,
                BankTxn.status == "approved",
            )
            .count()
        )

    for item in scored:
        inv_ids = [inv.id for inv in item.subset.invoices]
        snapshot = {
            str(inv.id): {
                "version": inv.version,
                "paid_paise": inv.paid_paise,
                "status": inv.status,
            }
            for inv in item.subset.invoices
        }
        reasons_payload = [
            {
                "signal": r.signal,
                "value": r.value,
                "contribution": r.contribution,
                "detail": r.detail,
            }
            for r in item.reasons
        ]
        sig_vals = {r.signal: r.value for r in item.reasons}
        features = extract_feature_vector(
            signal_values=sig_vals,
            payment_minor=txn.amount_paise,
            matched_total_minor=item.subset.matched_total_paise,
            invoices=item.subset.invoices,
            candidate_count=len(convertible_candidates),
            payment_currency=txn.currency,
            cust_usual_currency=(
                customer_match.customer.usual_currency if customer_match.customer else None
            ),
            cust_prior_approvals=cust_prior,
        )
        pred = predict_with_active_model(db, features, item.confidence, settings)
        final_routing = determine_routing(pred.final_confidence, settings)
        if pred.drift_detected:
            reasons_payload.append(
                {
                    "signal": "feature_drift",
                    "value": 1.0,
                    "contribution": 0.0,
                    "detail": "Live feature outside model training range",
                }
            )

        first_cross = next(
            (
                quotes_used.get(inv.currency.upper())
                for inv in item.subset.invoices
                if inv.currency.upper() in quotes_used
            ),
            None,
        )
        sugg = Suggestion(
            txn_id=txn.id,
            invoice_ids_json=json.dumps(inv_ids),
            invoice_snapshot_json=json.dumps(snapshot),
            matched_total_paise=item.subset.matched_total_paise,
            payment_currency=txn.currency,
            fx_rate_used=str(first_cross.rate) if first_cross else None,
            fx_rate_date=first_cross.as_of_date.isoformat() if first_cross else None,
            fx_source=first_cross.source if first_cross else None,
            variance_paise=item.variance.variance_paise,
            variance_type=item.variance.variance_type,
            variance_reason=item.variance.reason,
            confidence=pred.final_confidence,
            rule_confidence=item.confidence,
            learned_confidence=pred.learned_confidence,
            drift_detected=1 if pred.drift_detected else 0,
            routing=final_routing,
            reasons_json=json.dumps(reasons_payload),
            status="pending",
        )
        db.add(sugg)
        created.append(sugg)

    if not created or created[0].routing == "UNCLEAR":
        txn.status = "unapplied"
    else:
        txn.status = "suggested"
    txn.matched_at = now_iso

    db.flush()
    record_audit(
        db,
        action="RUN_MATCH",
        entity_type="bank_txn",
        entity_id=txn.id,
        after={
            "status": txn.status,
            "suggestions_count": len(created),
            "top_confidence": created[0].confidence if created else None,
            "missing_fx": sorted(missing_fx_currencies) if missing_fx_currencies else [],
        },
        actor=actor,
    )
    db.commit()
    return created


def run_match_all(db: Session, settings: Settings, actor: str = "finance_user") -> dict[str, int]:
    txns = (
        db.query(BankTxn)
        .filter(BankTxn.status.in_(["unmatched", "suggested", "unapplied"]))
        .order_by(BankTxn.id.asc())
        .all()
    )
    matched = 0
    for txn in txns:
        suggs = run_match_for_txn(db, txn.id, settings, actor=actor)
        if suggs:
            matched += 1
    return {"processed": len(txns), "matched": matched}
