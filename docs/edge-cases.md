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
| Auth & RBAC | Expired / missing JWT | Returns `401` (`TOKEN_EXPIRED` / `UNAUTHORIZED`) | `test_expired_token_rejected` |
| Auth & RBAC | Refresh token reuse | Revokes entire token family (`401 TOKEN_REUSE`) | `test_refresh_rotation_and_reuse_revokes_family` |
| Auth & RBAC | Repeated login failures | Locks account after 5 failures (`429 ACCOUNT_LOCKED`) | `test_login_lockout_after_repeated_failures` |
| Auth & RBAC | Role change or deactivation mid-session | Re-checked from DB on every request | `test_role_change_and_deactivation_take_effect_immediately` |
| Auth & RBAC | Analyst limit & maker-checker | `403` above limit or on self-approval of edited allocation | `test_analyst_limit_and_maker_checker_enforcement` |
| Multi-currency | Cross-currency match & approval | Decimal banker's rounding + stored FX rate snapshot | `test_cross_currency_match_approve_and_reporting` |
| Multi-currency | Missing or stale FX rate | Routed to `unapplied` / `UNCLEAR` with clear audit reason | `test_missing_or_stale_fx_rate_routes_to_unclear` |
| Multi-currency | Customer usual currency mismatch | Confidence penalized and `currency_mismatch` reason added | `test_same_non_base_currency_and_mismatch_penalty` |
| Multi-currency | FX rounding variance | Absorbed by FX spread and labelled `FX rounding` | `test_fx_rounding_variance_label` |
| Bank Feeds | Bad signature / replay / oversized | Rejected with `401` / `422` | `test_webhook_security_checks` |
| Bank Feeds | Partial batch & dead-letter retry | Good rows kept; failed batches go to `dead_letter` | `test_webhook_ingestion_dedupe_partial_batch_and_dead_letter` |
| Bank Feeds | Reversal / chargeback event | Creates linked negative txn and re-opens invoice | `test_reversal_reopens_approved_allocation` |
| ERP Sync | Failed ERP push | Approval preserved; outbox marked `failed`, circuit opens | `test_failed_erp_push_does_not_rollback_approval_and_opens_circuit` |
| ERP Sync | Invoice paid/edited in ERP | Dependent pending suggestions marked `stale` | `test_inbound_erp_sync_stales_modified_or_paid_invoices` |
| ML Ranker | Cold start / single-class / drift / mismatch | Clean `422` on train; drift flagged; mismatch falls back to rules | `test_train_shadow_assist_drift_and_mismatch` |

