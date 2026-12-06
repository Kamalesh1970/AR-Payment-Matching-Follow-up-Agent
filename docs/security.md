# Security Architecture

## Threat Model Summary

| Threat | Mitigation |
| --- | --- |
| Unauthorized API access | JWT Bearer access tokens (15m TTL) + DB user/role check on every request |
| Brute-force password guessing | `bcrypt` password hashing + account lockout (`429`) after 5 failed attempts |
| Stolen refresh token reuse | SHA-256 hashed refresh tokens with rotation and family revocation on reuse |
| Self-approval / privilege abuse | Role limits (`ANALYST` <= ₹1,00,000) + server-side maker-checker enforcement |
| Forged or replayed bank webhooks | HMAC-SHA256 constant-time verification + ±300s timestamp window + idempotency key |
| Prompt injection in remittance notes | Untrusted notes wrapped in `<untrusted_note>`, PII-masked, validated against DB |
| CSV formula injection | Leading `=`, `+`, `-`, `@`, `\t`, `\r` escaped on export helpers |

## Auth & Session Flow

1. `POST /api/v1/auth/login` verifies credentials, resets failure counter, issues a short-lived JWT access token (`15m`) and an HttpOnly refresh token (`7d`, stored as SHA-256 hash).
2. `POST /api/v1/auth/refresh` rotates the refresh token within the same `family_id`. If a previously revoked token is presented again (`TOKEN_REUSE`), the entire `family_id` is revoked immediately.
3. Every protected request loads the `User` row from the database so role changes and account deactivation take effect immediately.

## Webhook Verification

Webhooks to `POST /api/v1/feeds/{provider_id}/webhook` require:
- `X-Remit-Timestamp`: Unix epoch seconds within `±300s` of server time.
- `X-Remit-Signature`: `sha256=<hex>` HMAC-SHA256 over `"{timestamp}." + raw_body` verified with `hmac.compare_digest`.
- `X-Idempotency-Key`: Per-provider unique event key.

## Secrets Handling

- Secrets (`JWT_SECRET_KEY`, `BANK_FEED_WEBHOOK_SECRET`, `ANTHROPIC_API_KEY`) are read from environment variables via `Settings` and never logged or committed.
- `.env` is excluded by `.gitignore`; `.env.example` holds non-production defaults only.

