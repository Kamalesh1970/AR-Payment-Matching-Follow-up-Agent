# Architecture

## System Overview

```mermaid
flowchart LR
    UI["React + TypeScript UI<br/>(TanStack Query, Recharts)"] -->|"/api/v1 REST"| API["FastAPI Router Layer"]
    API --> ING["Ingestion Service<br/>(CSV + Dedupe)"]
    API --> MATCH["Matching Orchestrator"]
    API --> ALLOC["Allocation Service<br/>(Atomic + Idempotent)"]
    API --> FUP["Follow-up Service<br/>(Draft-only)"]
    MATCH --> EXT["Extractor Interface<br/>(Rules default / Optional LLM)"]
    MATCH --> CAND["Candidate Selector<br/>(rapidfuzz + caps)"]
    MATCH --> SOLV["Subset-Sum Solver<br/>(Combinations / Integer DP)"]
    MATCH --> SCOR["Scorer & Variance<br/>(Weighted + Ambiguity Penalty)"]
    ALLOC --> DB[("SQLite / PostgreSQL<br/>(SQLAlchemy + Alembic)")]
    ING --> DB
    FUP --> DB
    ALLOC --> AUD["Audit Event Log"]
```

## Matching & Human-in-the-Loop Flow

```mermaid
sequenceDiagram
    participant Staff as Finance Staff
    participant API as FastAPI
    participant Engine as Deterministic Matcher
    participant DB as SQLite/Postgres

    Staff->>API: POST /api/v1/match-all
    API->>Engine: Normalize note + extract refs
    Engine->>DB: Load customers & open/partial invoices
    Engine->>Engine: Fuzzy match customer -> DP subset-sum -> score -> variance
    Engine->>DB: Save top 3 pending Suggestions + invoice version snapshot
    API-->>Staff: Return ranked suggestions (HIGH / REVIEW / UNCLEAR)
    Staff->>API: POST /api/v1/suggestions/{id}/approve
    API->>DB: Verify invoice versions (409 if stale) & apply allocations atomically
    API->>DB: Learn payer alias + invalidate overlapping suggestions + write AuditEvent
    API-->>Staff: 200 OK (idempotent on retry)
```

