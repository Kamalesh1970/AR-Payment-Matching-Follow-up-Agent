# Architecture Decision Records

## ADR-001: Hybrid Extraction + Deterministic Matching
- **Decision**: Use deterministic Python for all candidate selection, subset-sum solving, scoring, and arithmetic. Restrict any optional LLM to extracting invoice numbers and payer hints from untrusted notes.
- **Why**: Financial reconciliation requires reproducible, auditable math with zero hallucination risk.

## ADR-002: Integer Minor Units (Paise) for Money
- **Decision**: Store and compute all monetary values as `BigInteger` paise (`₹1 = 100 paise`), parsing CSVs via `Decimal`.
- **Why**: Eliminates binary floating-point rounding errors in subset-sum and ledger allocations.

## ADR-003: Mandatory Human-in-the-Loop (HITL) Approval
- **Decision**: Matching generates `pending` suggestions only; invoices are updated only on explicit `POST /suggestions/{id}/approve`.
- **Why**: Prevents silent misapplication of short payments, TDS deductions, or ambiguous transfers.

## ADR-004: SQLite Default with PostgreSQL via `DATABASE_URL`
- **Decision**: Default to SQLite for zero-config local/demo runs while using SQLAlchemy 2.x + Alembic so PostgreSQL works via `DATABASE_URL`.
- **Why**: Keeps local onboarding to one command while supporting production concurrency in Docker/Postgres.

