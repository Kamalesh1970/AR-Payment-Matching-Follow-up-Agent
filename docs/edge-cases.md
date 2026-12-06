# Edge Cases Matrix

| Category | Case | Handling | Test Name |
| --- | --- | --- | --- |
| Payment data | Empty note | Falls back to payer + amount + date signals | `test_headline_demo_abc_traders_review_band` |
| Payment data | Note referencing unknown invoice | Discards unknown ref and adds `unknown_reference` reason | `test_extract_invoice_refs_variants` |
| Payment data | Payer name differs / abbreviated | Fuzzy match via `rapidfuzz` + learned aliases on approval | `test_normalize_payer_name_strips_suffixes` |
| Payment data | Duplicate bank entry / CSV upload | Dedupe via `external_ref` and `dedupe_hash` | `test_full_import_match_approve_and_idempotency` |
| Payment data | Zero or negative (refund/reversal) | Ingestion accepts; matcher routes to `unapplied` | `test_parse_inr_to_paise_formats` |
| Payment data | Commas, decimals, currency symbols | Parsed with `Decimal` to integer paise | `test_parse_inr_to_paise_formats` |
| Matching | Short payment with TDS (1/2/10%) | Classified as `SHORT` with TDS hint | `test_variance_classifications` |
| Matching | Excess payment | Stored in `customer.credit_balance_paise` | `test_excess_payment_adds_customer_credit_and_learns_alias` |
| Matching | Ambiguous combinations | Top-2 within 0.05 capped at `REVIEW` | `test_headline_demo_abc_traders_review_band` |
| Matching | Large candidate set (50+ invoices) | Capped at 30 candidates + bucketed integer DP | `test_large_candidate_set_dp_performance` |
| Matching | Overlapping pending suggestions | Approving one marks overlapping pending ones `stale` | `test_overlapping_pending_suggestion_invalidated` |
| Workflow | Double approve (idempotency) | Returns `idempotent_replay: true` without re-applying | `test_full_import_match_approve_and_idempotency` |
| Workflow | Stale suggestion (invoice changed) | Version/paid_paise mismatch returns HTTP `409` | `test_stale_suggestion_returns_409` |
| Workflow | Edited allocation with variance | Requires `acknowledge_variance=true` (else `422`) | `test_edited_allocation_requires_variance_ack` |
| Workflow | Reject then re-run matching | Marks rejected and allows fresh `POST /match` | `test_reject_and_rerun_matching` |
| Follow-up | Disputed invoice | Excluded from overdue queue; `409` on draft | `test_followup_stages_disputed_missing_email_and_snooze` |
| Follow-up | Customer with no email | Generates draft with `missing_email_warning: true` | `test_followup_stages_disputed_missing_email_and_snooze` |
| Follow-up | Promise-to-pay snooze | Sets `suppressed_until` on overdue queue | `test_followup_stages_disputed_missing_email_and_snooze` |
| Follow-up | Invoice changed after draft | Flags `has_stale_draft: true` | `test_followup_stages_disputed_missing_email_and_snooze` |
| Security | Prompt injection in note | Untrusted tags + schema/DB validation; rule default | `test_prompt_injection_ignored_by_rule_extractor` |
| Security | Oversized notes | Truncated to `max_note_length` (1000) | `test_oversized_note_truncated` |
| Security | CSV formula injection | Leading `=`, `+`, `-`, `@` escaped on export helper | `test_csv_formula_injection_sanitized` |
| Security | PII before LLM call | Emails, phones, and account numbers redacted | `test_mask_pii_redacts_email_phone_account` |

