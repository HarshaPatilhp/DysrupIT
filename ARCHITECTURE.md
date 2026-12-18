# TOI – Unified Investigation Intelligence Platform Architecture

## 1. Existing Workspace Discovery
Inspection of `TOI POC/` confirmed an empty workspace (0 pre-existing source files, schemas, or documentation). Accordingly, this platform implements a clean, modular architecture designed from the ground up with full backend, database, forensic processing, OSINT provider integration, reporting, RBAC security, and a React + TypeScript investigation console.

## 2. High-Level System Architecture

```mermaid
flowchart TB
    UI["React + TypeScript + Tailwind UI\n(13 Integrated Workspaces & Dashboards)"]
    API["FastAPI REST Gateway (/api/*)\nOpenAPI / Swagger | Auth Middleware | RBAC"]

    subgraph Core["A. TOI Core Investigation Engine"]
        INV["Investigations, Assignments,\nNotes, Timeline & Conclusions"]
        DASH["Unified Dashboard &\nGlobal Search"]
    end

    subgraph Forensics["B. Digital Forensic Layer"]
        REG["Evidence Intake &\nMagic-Byte Validation"]
        HASH["SHA-256 Hashing &\nIntegrity Verification"]
        EXAM["Safe Metadata Extractor\n(PDF, PNG/JPG, JSON, CSV, TXT)"]
        COC["Append-Only Chain of Custody"]
    end

    subgraph OSINT["C. OSINT Intelligence Layer"]
        TASK["OSINT Research Tasks"]
        PROV["Provider Abstraction\n(Demo Curated | Live Optional | Manual)"]
        FIND["Finding Triage, Verification\n& Evidence Cross-Linking"]
    end

    subgraph CrossCutting["D. Reporting, Security & Storage"]
        REP["Report Engine (PDF / CSV)\nFact vs Extraction vs Unverified Separation"]
        AUTH["Auth & RBAC\n(ADMIN, INVESTIGATOR, ANALYST, VIEWER)"]
        AUDIT["Append-Only Audit Logs &\nNotifications"]
        DB["SQLAlchemy ORM + Alembic\n(SQLite Local / PostgreSQL Production)"]
        STORE["StorageBackend Abstraction\n(Immutable Originals vs Derived Outputs)"]
    end

    UI -->|HTTPS / Bearer JWT| API
    API --> Core
    API --> Forensics
    API --> OSINT
    API --> REP
    API --> AUTH
    Core --> DB
    Forensics --> DB
    Forensics --> STORE
    OSINT --> DB
    REP --> DB
    REP --> STORE
    AUTH --> DB
    AUDIT --> DB
```

## 3. Core Architectural Principles

1. **Modular Domain Boundaries**:
   - **TOI Core** owns investigation lifecycle (`New` -> `Active` -> `Under Review` -> `Pending Verification` -> `Escalated` -> `Closed`), investigator assignments, unified timeline aggregation, notes, and formal conclusions.
   - **Forensic Layer** owns file ingestion validation, immutable storage, SHA-256 baseline hashing, on-demand integrity verification, safe metadata inspection (never executing uploaded files), examination records, findings, and the append-only chain-of-custody ledger.
   - **OSINT Layer** owns lawful open-source research tasks, configurable provider discovery, finding verification triage, relevance scoring, and explicit cross-linking (`EvidenceOSINTLink`) to forensic evidence.
2. **Strict Epistemic Separation**:
   - Original evidence files live in `storage/evidence_originals/` and are never modified or executed.
   - Automatically extracted metadata and regex/statistical text indicators are tagged distinctly from human investigator observations and verified conclusions.
   - OSINT findings carry explicit `origin_type` (`DEMONSTRATION`, `MANUAL_ENTRY`, `LIVE_PUBLIC_API`) and `verification_status` (`Unverified`, `Pending Verification`, `Verified`, `Disputed`), ensuring demonstration or unverified items are never presented as live or verified conclusions.
3. **Database Portability**:
   - Built on SQLAlchemy 2.0 + Alembic migrations using portable column types.
   - Runs natively on SQLite (`PRAGMA foreign_keys=ON`, WAL mode) for zero-daemon local development and testing, and targets PostgreSQL 16 (`psycopg`) in Docker Compose / production deployments.
4. **Role-Based Access Control (RBAC) & Auditability**:
   - Roles: `ADMIN`, `INVESTIGATOR`, `ANALYST`, `VIEWER`.
   - Every authentication attempt, evidence access/download/transfer, integrity check, OSINT query, report generation, and admin change emits an immutable `AuditLog` record.
