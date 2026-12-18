# TOI – Unified Investigation Intelligence Platform

> **SYNTHETIC DEMONSTRATION NOTICE:** All seeded users, investigations, evidence artifacts, domains (`*.example`), IPv4 test blocks (`203.0.113.0/24`, `198.51.100.0/24`), and OSINT demonstration records are harmless synthetic fixtures created for PoC validation.
>
> **NON-DETERMINATION GUARDRAIL:** TOI is an investigative decision-support and evidence-organisation platform. It does **not** independently determine guilt, identity, or criminal activity. Candidate relationships and forensic indicators require human review.

## 1. Platform Overview

TOI integrates:
- **TOI Core Investigation Engine**: Case lifecycle (`New`, `Active`, `Under Review`, `Pending Verification`, `Escalated`, `Closed`), personnel assignments, notes, unified activity timeline, and retention/legal-hold metadata.
- **ForensicLens (Digital Forensics Layer)**:
  - Immutable original file storage (`evidence_originals/`) separated from derived outputs (`derived/`).
  - Magic-byte & size validation (never executing uploaded files) for `.pdf`, `.txt`, `.csv`, `.json`, `.png`, `.jpg`/`.jpeg`, `.mp4`, `.avi`, `.mov`.
  - SHA-256 baseline hashing & on-demand integrity verification + append-only Chain of Custody ledger.
  - **Image Examination**: EXIF/PNG metadata, perceptual hashes (`pHash`, `dHash`, `aHash`), duplicate & near-duplicate detection, compression indicators, and Error Level Analysis (ELA) derived maps.
  - **Video Examination**: OpenCV container/codec/FPS/duration/resolution extraction, thumbnail & key-frame extraction with exact frame timestamps, duplicate-frame detection, and temporal consistency indicators.
  - **Document & OCR Examination**: Per-page PDF text (`pdfplumber`), TXT/CSV/JSON parsing, scanned PDF rendering (`pypdfium2`) + optional offline OCR (`pytesseract` / Windows WinRT OCR when available on host), and near-duplicate text detection.
  - **Evidence Provenance**: `ProcessingJob` & `EvidenceDerivedArtifact` tracking tool name, version, duration, and input/output SHA-256 hashes.
- **OSINT Intelligence Layer**:
  - Configurable public-source providers: curated demonstration datasets (`demo_curated`, `demo_gov_registry`, `demo_news_archive`), optional live public search (`live_public_web`, `live_rdap_domain`), manual finding entry, and public URL snapshots (`SourceSnapshot`) with duplicate content detection.
- **TOI Intelligence (Multimodal Correlation Engine)**:
  - Entity extraction & normalisation (`Bangalore` → `Bengaluru`, dates with uncertain-date flagging, organisations, domains, IPs, emails, reference IDs) with exact source provenance.
  - Weighted composite correlation combining identifier matching (with single-entity safeguards), TF-IDF cosine & sequence text similarity, perceptual image similarity, and temporal overlap + contradiction detection.
  - **Interactive Relationship Graph** (`NetworkX` backend + SVG pan/zoom inspector UI).
  - **Chronological Intelligence Timeline** (strictly separating Collection, Publication, and Extracted Event dates).
  - **Investigator Review & Verification Queue** (`Confirmed for investigative relevance`, `Rejected`, `Unresolved`, `Requires further examination`).
- **Advanced Reporting Engine**: PDF (ReportLab) & CSV exports strictly separating verified facts, automated extractions, AI-assisted correlation leads, investigator observations, and human review decisions.
- **Research Evaluation Framework**: Live synthetic ground-truth benchmark measuring precision, recall, F1, false-merge rate, visual similarity under cropping/recompression, and OSINT duplicate detection.
- **Security & RBAC**: PBKDF2-HMAC-SHA256 passwords, HS256 JWT + revocable `UserSession`, 4 roles (`ADMIN`, `INVESTIGATOR`, `ANALYST`, `VIEWER`), and append-only `AuditLog`.

## 2. Quick Start (Local Windows / Linux / macOS)

### Prerequisites
- Python 3.12+ (tested on Python 3.13.15)
- Node.js 20+ and npm (tested on Node 24.21.0)
- Optional: `tesseract` binary on `PATH` for Tesseract OCR (on Windows, built-in `Windows.Media.Ocr` is also supported if user profile language packs are installed).

### Setup & Run
1. Copy `.env.example` to `.env` (optional; defaults run cleanly on local SQLite):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Install backend dependencies & run migrations + seed:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   Push-Location backend
   ..\.venv\Scripts\python.exe -m alembic upgrade head
   ..\.venv\Scripts\python.exe -m app.seed
   Pop-Location
   ```
3. Install frontend dependencies & start dev servers:
   ```powershell
   npm --prefix frontend install
   .\scripts\start-dev.ps1
   ```
   Or run manually in two terminals:
   - Backend: `cd backend; ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`
   - Frontend: `npm --prefix frontend run dev`

4. Open the UI at `http://localhost:5173` (API Swagger docs at `http://127.0.0.1:8000/api/docs`).

### Docker Compose (PostgreSQL 16 + FastAPI + Nginx)
```bash
docker compose up --build
```
UI is served on `http://localhost:3000` and API on `http://localhost:8000/api/docs`.

## 3. Synthetic Demo Credentials

| Role | Username | Password | Scope |
|---|---|---|---|
| `ADMIN` | `admin` | `AdminPass!2026` | Full governance, users, settings, audit logs, all cases |
| `INVESTIGATOR` | `investigator` | `Investigator!2026` | Create/manage assigned cases, evidence, OSINT, reports |
| `ANALYST` | `analyst` | `Analyst!2026` | ForensicLens exams, integrity checks, correlation, reviews |
| `VIEWER` | `viewer` | `Viewer!2026` | Read-only access to `TOI-2026-0001` (raw evidence download restricted) |

## 4. Known Limitations & Future Roadmap

- **OCR Availability**: Requires host `tesseract` binary or Windows OCR language pack; when unavailable, ForensicLens reports `UNAVAILABLE` transparently rather than fabricating text.
- **External Paid Search APIs**: SerpAPI and Bing connectors are configuration-ready placeholders; when keys are unset, they are skipped without mocking live responses.
- **Future Roadmap**:
  1. Async worker queue (Celery/RQ) for large video/PDF batch processing.
  2. S3/MinIO object-storage backend implementing `StorageBackend` with envelope encryption at rest.
  3. Multilingual transformer embeddings once GPU/ONNX runtime policies are provisioned.
