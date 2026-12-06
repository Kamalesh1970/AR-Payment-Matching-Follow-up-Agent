# Remit

Deterministic Accounts Receivable payment matching and overdue follow-up agent with mandatory human approval.

![CI](https://img.shields.io/badge/CI-GitHub%20Actions-blue)
![Tests](https://img.shields.io/badge/tests-47%20passed-brightgreen)
![Coverage](https://img.shields.io/badge/services%20%2B%20ml%20coverage-88%25-green)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

> Screenshot / Demo GIF placeholder: Start the app locally, open `http://localhost:5173`, click **Match All**, select **ABC TRDRS (₹1,45,000)**, and capture the Matching screen showing the ₹5,000 SHORT variance banner and signal breakdown.

## The Problem

Finance teams reconciling incoming bank credits against open invoices face four recurring issues:
1. Unclear remittance notes (for example, `"inv pmt oct"`, empty notes, or only a sender alias).
2. Single transfers paying multiple invoices at once.
3. Short or excess payments caused by TDS deductions, bank fees, early discounts, or disputes.
4. Manual, inconsistent overdue follow-up.

For example, when **ABC TRDRS** transfers **₹1,45,000** with the note `"inv pmt oct"` against open invoices `INV-1041` (₹60,000), `INV-1047` (₹50,000), and `INV-1052` (₹40,000), the combined total is ₹1,50,000—leaving a ₹5,000 short payment that requires human review before posting.

## The Solution

- Deterministic matching engine ranks top 3 invoice combinations with machine-readable signal contributions.
- Integer minor-unit (`paise`) arithmetic eliminates floating-point rounding drift.
- Human in the loop by design: suggestions never alter invoice balances until explicitly approved.
- Atomic, idempotent approval workflow detects stale suggestions (`409 Conflict`) and records full before/after audit events.
- Draft-only overdue follow-up queue groups receivables by customer and ageing stage without auto-sending.

## How It Works

```mermaid
flowchart LR
    UI["React + TypeScript UI"] -->|"/api/v1"| API["FastAPI API"]
    API --> ING["CSV Ingestion"]
    API --> MATCH["Matching Pipeline"]
    API --> ALLOC["Atomic Allocation"]
    API --> FUP["Draft-Only Follow-ups"]
    MATCH --> EXT["Rule / Optional LLM Extractor"]
    MATCH --> SOLV["Subset-Sum DP Solver"]
    ALLOC --> DB[("SQLite / PostgreSQL")]
```

```mermaid
sequenceDiagram
    participant Staff as Finance Staff
    participant API as FastAPI
    participant Engine as Matcher
    participant DB as Database

    Staff->>API: POST /api/v1/match-all
    API->>Engine: Normalize -> Fuzzy Customer -> DP Solver -> Score
    Engine->>DB: Persist top 3 pending Suggestions + version snapshot
    Staff->>API: POST /api/v1/suggestions/{id}/approve
    API->>DB: Verify snapshot (409 if stale) -> Allocate -> AuditEvent
```

## Matching Algorithm Summary

Pipeline: `Candidate Selection -> Subset-Sum Solver -> Weighted Scoring -> Variance Classification -> Confidence Routing`

| Step | Input (`ABC TRDRS` ₹1,45,000) | Output |
| --- | --- | --- |
| 1. Customer Match | `"ABC TRDRS"` vs aliases | `ABC Traders` (`1.00` similarity) |
| 2. Candidates | Open/partial invoices of `ABC Traders` | `INV-1041`, `INV-1047`, `INV-1052`, `INV-1058` |
| 3. Solver | Target `14,500,000` paise (±5% tolerance) | `INV-1041 + INV-1047 + INV-1052` (`15,000,000` paise) |
| 4. Scoring | `0.35*0 + 0.35*0.9667 + 0.15*1.0 + 0.15*0.81` | `0.61` confidence |
| 5. Variance & Route | `14,500,000 - 15,000,000 = -500,000` | `SHORT` ₹5,000 (`3.33%`), routed to **`REVIEW`** |

See [docs/matching-algorithm.md](docs/matching-algorithm.md) for full details.

## Key Design Decisions

- **Hybrid extraction + deterministic math**: Optional LLM only extracts invoice references from notes; all matching and arithmetic is deterministic Python ([docs/decisions.md](docs/decisions.md#adr-001-hybrid-extraction--deterministic-matching)).
- **Integer paise money**: All currency values use `BigInteger` paise and `Decimal` CSV parsing ([docs/decisions.md](docs/decisions.md#adr-002-integer-minor-units-paise-for-money)).
- **Idempotent approvals + stale checks**: Double-clicks replay safely; mutated invoices return `409 Conflict` ([docs/decisions.md](docs/decisions.md#adr-003-mandatory-human-in-the-loop-hitl-approval)).
- **Audit trail**: Every state change writes before/after JSON snapshots to `audit_events`.
- **Prompt-injection defense**: Untrusted remittance notes are PII-masked, wrapped in `<untrusted_note>` tags, and validated against Pydantic schemas and real database invoice numbers.

## Edge Cases Handled

| Case | Handling | Reference |
| --- | --- | --- |
| Empty / unclear note | Falls back to payer, amount, and ageing signals | [docs/edge-cases.md](docs/edge-cases.md) |
| Duplicate CSV uploads | Deduped via `external_ref` and `dedupe_hash` | [docs/edge-cases.md](docs/edge-cases.md) |
| Short payment (TDS / bank charge) | Classified with rate/fee hint; `SHORT` banner shown | [docs/edge-cases.md](docs/edge-cases.md) |
| Excess payment | Credited to `customer.credit_balance_paise` | [docs/edge-cases.md](docs/edge-cases.md) |
| Stale or overlapping suggestions | Version check returns `409`; overlaps marked `stale` | [docs/edge-cases.md](docs/edge-cases.md) |
| Disputed / snoozed / missing email | Disputed excluded; snoozed flagged; missing email warned | [docs/edge-cases.md](docs/edge-cases.md) |

## Tech Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, RapidFuzz, SQLite / PostgreSQL
- **Frontend**: React 18, TypeScript (strict), Vite, Tailwind CSS, TanStack Query, Recharts
- **Tooling**: pytest, pytest-cov, ruff, black, ESLint, GitHub Actions, Docker Compose

## Quick Start

### Live Demo

- **Web App**: `https://<your-remit-web>.onrender.com`
- **API Docs**: `https://<your-remit-api>.onrender.com/docs`

### Deployment (Render)

Remit deploys as three Render services defined in [render.yaml](render.yaml):
- `remit-db`: Managed PostgreSQL (`free` plan)
- `remit-api`: Python 3.11.9 web service (`rootDir: backend`, `startCommand: bash start.sh`, `healthCheckPath: /health`)
- `remit-web`: Static site (`rootDir: frontend`, `npm ci && npm run build`, `staticPublishPath: dist`, rewrite `/* -> /index.html`)

**Blueprint Steps**:
1. Push this repo to GitHub, then in Render choose **New -> Blueprint** and select the repository.
2. After the first deploy creates both URLs, set the two remaining environment variables in the Render dashboard:
   - On `remit-api`: `CORS_ORIGINS=https://<your-remit-web>.onrender.com` (exact origin, no trailing slash, never `*` in production).
   - On `remit-web`: `VITE_API_URL=https://<your-remit-api>.onrender.com/api/v1` (include `/api/v1`).
3. **Important**: Vite bakes `VITE_API_URL` into the static bundle at build time, so trigger a **Manual Deploy -> Clear build cache & deploy** on `remit-web` after setting `VITE_API_URL`.

**Seeding & Free-Tier Notes**:
- `remit-api` sets `SEED_DEMO_DATA=true` in `render.yaml`, which seeds the 5 demo customers, 25 invoices, 12 bank credits, and demo users once on first startup when `customers` is empty. Set `SEED_DEMO_DATA=false` for real environments—demo users are for demo use only.
- On Render's free tier, `remit-api` sleeps after inactivity. The frontend detects `502/503/504` or network errors and displays `"The server is starting up, this can take up to a minute"` with automatic 4-second retries.

| Symptom | Likely Cause | Fix |
| --- | --- | --- |
| `SECRET_KEY must be at least 32 characters` on boot | Placeholder or short secret in `ENVIRONMENT=production` | Let Render `generateValue: true` create `SECRET_KEY` and `WEBHOOK_SECRET` |
| CORS error in browser | Missing/mismatched `CORS_ORIGINS` | Set `CORS_ORIGINS=https://<your-remit-web>.onrender.com` on `remit-api` |
| Frontend still calls `localhost:8000` | `remit-web` was built before `VITE_API_URL` was set | Set `VITE_API_URL` on `remit-web` and trigger a rebuild |
| `404` on browser refresh of sub-routes | Missing SPA rewrite | Verify `render.yaml` rewrite `/* -> /index.html` and `frontend/public/_redirects` |

### Docker (3 commands)

```bash
cp .env.example .env
docker compose up --build -d
# Open http://localhost:5173 (API docs at http://localhost:8000/docs)
```

### Local Development

Using `Makefile` from the repository root:

```bash
make install
make migrate
make seed
make dev-api   # terminal 1 -> http://localhost:8000
make dev-web   # terminal 2 -> http://localhost:5173
```

Or manually:

```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
alembic upgrade head
python -m app.seed.runner
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev -- --port 5173
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./remit.db` | SQLAlchemy DB URL (PostgreSQL supported) |
| `ANTHROPIC_API_KEY` | `""` | Enables optional LLM note extractor |
| `MATCH_TOLERANCE_PCT` | `0.05` | Subset-sum percentage tolerance |
| `MATCH_TOLERANCE_ABS_PAISE` | `10000` | Minimum absolute tolerance (₹100) |
| `MAX_CANDIDATES` | `30` | Maximum open invoices evaluated per credit |
| `MAX_COMBO_SIZE` | `6` | Maximum invoices per subset combination |
| `HIGH_CONFIDENCE_THRESHOLD` | `0.90` | Minimum score for `HIGH` routing |
| `REVIEW_CONFIDENCE_THRESHOLD` | `0.60` | Minimum score for `REVIEW` routing |
| `AMBIGUITY_GAP_THRESHOLD` | `0.05` | Gap below which top-2 ties route to `REVIEW` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |

## Authentication and RBAC

JWT Bearer access tokens (`15m` expiry) with rotating SHA-256 hashed refresh tokens (`7d`), reuse family revocation, login lockout after 5 failures, and server-side maker-checker enforcement above `₹1,00,000`.

| Role | Demo Account (Demo-Only) | Permissions |
| --- | --- | --- |
| `VIEWER` | `viewer@remit.local` / `Viewer123!` | Read-only access to all dashboards, queues, and audit logs |
| `ANALYST` | `analyst@remit.local` / `Analyst123!` | Run matching, draft/snooze follow-ups, submit edits, approve up to ₹1,00,000 |
| `APPROVER` | `approver@remit.local` / `Approver123!` | Approve any amount, resolve variances, retry ERP outbox (maker-checker enforced) |
| `APPROVER` | `approver2@remit.local` / `Approver123!` | Second approver for maker-checker verification |
| `ADMIN` | `admin@remit.local` / `Admin123!` | User management, CSV/FX imports, ERP inbound sync, model activation, demo reset |

See [docs/security.md](docs/security.md) for the threat model and token rotation details.

## Multi-Currency

- Invoices, bank credits, and allocations store ISO 4217 `currency` and integer minor units (`INR` 2, `JPY` 0, `KWD` 3).
- Cross-currency matching converts via `ManualRateProvider` using `Decimal` banker's rounding (`ROUND_HALF_EVEN`) and widens tolerance by `FX_SPREAD_PCT`.
- Missing or stale FX rates route transactions to `UNCLEAR` / `unapplied`.

## Integrations (Bank Feeds & ERP)

| Integration | Status | Notes |
| --- | --- | --- |
| `mock_bank` Webhook | Working (Local/Test) | HMAC-SHA256 signed webhook + `scripts/simulate_bank_feed.py` |
| `aa_mock` Account Aggregator | Assumed Schema Adapter | Documented in [docs/integrations.md](docs/integrations.md); not certified against live AA |
| `LocalFileErpConnector` | Working (Local/Test) | Reads inbox JSON/CSV, writes receipt JSON + Tally XML to outbox |
| `TallyXmlExporter` | Generated Format | Public Tally Receipt XML format; not validated against a live Tally instance |
| `ZohoBooksConnector` / `NetSuiteConnector` | Interface Skeletons | Documented OAuth scopes/mappings only; raise `NotImplementedError` |

## Calibrated ML Ranker

- Runs in **SHADOW** mode by default: computes `learned_confidence` alongside `rule_confidence` without altering deterministic routing.
- Optional **ASSIST** mode bounds adjustments to `±0.10` and never crosses `HIGH` (`0.90`) alone.
- **Evaluation Caveat**: The bundled demo model is trained on **SYNTHETIC** decision history (`scripts/generate_synthetic_decisions.py`); see [docs/ranker-evaluation.md](docs/ranker-evaluation.md).

## Demo Walkthrough

1. Start backend (`uvicorn app.main:app --reload --port 8000`) and frontend (`npm run dev -- --port 5173`).
2. Sign in as `analyst@remit.local` (`Analyst123!`).
3. Send a simulated signed bank webhook: `cd backend && .venv/bin/python scripts/simulate_bank_feed.py`.
4. In **Matching**, select **ABC TRDRS (₹1,45,000)** (`UTR-1001`). Observe `INV-1041 + INV-1047 + INV-1052`, the **SHORT PAYMENT of ₹5,000 (3.33%)** banner, and the Rule vs Learned score in shadow mode.
5. Uncheck one invoice, acknowledge the variance, and click **Submit Edit** (above the ₹1,00,000 analyst limit).
6. Sign out, sign in as `approver2@remit.local` (`Approver123!`), and click **Approve Match**.
7. Open **Integrations** to inspect the acknowledged ERP outbox item and view the generated **Tally XML** receipt voucher.

## API Overview

Interactive OpenAPI docs: `http://localhost:8000/docs` (all endpoints under `/api/v1`):

- `POST /imports/invoices`, `POST /imports/bank-statement` — CSV ingestion with row-level validation
- `GET /transactions`, `GET /transactions/{id}`, `POST /transactions/{id}/match`, `POST /match-all`
- `POST /suggestions/{id}/approve`, `POST /suggestions/{id}/reject`
- `GET /invoices`, `GET /customers/{id}`
- `GET /followups/overdue`, `POST /followups/{invoice_id}/draft`, `POST /followups/{invoice_id}/snooze`
- `GET /audit`, `GET /metrics`, `POST /admin/reset-demo`

## Testing and Coverage

```bash
make test   # runs pytest --cov=app/services --cov=app/ml --cov-report=term-missing
make lint   # runs ruff, black --check, and eslint
```

```text
47 passed in 122.64s
app/services/ + app/ml/ total coverage: 88% (1735 stmts, 203 miss)
```

## Project Structure

```text
.
├── .env.example
├── .github/
│   └── workflows/
│       └── ci.yml
├── .gitignore
├── Makefile
├── README.md
├── docker-compose.yml
├── docs/
│   ├── architecture.md
│   ├── decisions.md
│   ├── edge-cases.md
│   └── matching-algorithm.md
├── backend/
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── migrations/
│   ├── app/
│   │   ├── main.py, config.py, db.py, exceptions.py
│   │   ├── api/        (admin, audit, followups, imports, invoices, serializers, suggestions, transactions)
│   │   ├── models/     (allocation, audit_event, bank_txn, customer, followup, invoice, suggestion)
│   │   ├── schemas/    (common)
│   │   ├── seed/       (data, runner, sample CSVs)
│   │   └── services/   (allocation, audit, candidates, extractor/, followup, ingestion, matching, normalizer, scoring, solver, variance)
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       └── integration/
└── frontend/
    ├── Dockerfile
    ├── .eslintrc.cjs
    ├── index.html
    ├── package.json
    ├── postcss.config.js
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── api/
        ├── components/
        ├── features/   (audit, dashboard, import, matching, overdue)
        ├── hooks/
        ├── lib/
        └── types/
```



