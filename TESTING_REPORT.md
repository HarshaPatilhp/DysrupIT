# TOI Platform – Testing & Verification Report

**Test Date:** 2026-12-18  
**Environment:** Windows, Python 3.13.15, FastAPI, SQLAlchemy 2.0.59, SQLite (isolated temp DBs per test session), Node v24.21.0, Vite 6.4.6.

## 1. Automated Backend Test Suite (`pytest`)

Command executed after all final edits:
```powershell
.\.venv\Scripts\python.exe -m pytest -v backend\tests
```
**Result:** **11 passed, 0 failed** (11.28s).

| Test File | Test Case | Status | Verified Coverage |
|---|---|---|---|
| `test_auth_rbac.py` | `test_login_logout_and_session_revocation` | PASSED | Login 401/200, `/api/auth/me`, logout session revocation |
| `test_auth_rbac.py` | `test_rbac_enforcement_across_roles` | PASSED | Admin-only routes, Viewer 403 on write/audit/unassigned case/raw download |
| `test_auth_rbac.py` | `test_admin_user_lifecycle_and_settings_update` | PASSED | User creation, deactivation (403 on login), policy updates |
| `test_investigations.py` | `test_investigation_lifecycle_notes_and_assignments` | PASSED | Case creation, status transitions, assignments, verified notes, timeline |
| `test_forensics_custody.py` | `test_file_validation_rejects_malicious_or_invalid_payloads` | PASSED | Rejects `.exe`, MZ-spoofed `.txt`, invalid PNG, 0-byte file, malformed JSON |
| `test_forensics_custody.py` | `test_evidence_upload_sha256_examination_and_custody_flow` | PASSED | PDF/PNG/JSON intake, SHA-256, EXIF, exam, custody transfer, tamper `MISMATCH` detection |
| `test_forensiclens_and_intelligence.py` | `test_forensiclens_image_ela_video_keyframes_and_doc_ocr` | PASSED | Image ELA & pHash, MP4 metadata & keyframes, near-duplicate doc detection, provenance |
| `test_forensiclens_and_intelligence.py` | `test_toi_intelligence_entities_correlation_graph_timeline_reviews_snapshots_and_eval` | PASSED | `Bangalore`→`Bengaluru` normalisation, uncertain dates, multimodal correlation, NetworkX graph, intelligence timeline, reviewer decisions, OSINT snapshot duplicates, CSV report, evaluation run |
| `test_osint_integration.py` | `test_osint_task_live_disabled_warning_and_linking` | PASSED | Demo vs disabled live provider warnings, triage, evidence linking, cross-case 400 guard, CSV/JSON export |
| `test_reporting_audit.py` | `test_report_generation_pdf_and_csv_and_audit_logs` | PASSED | PDF (`%PDF-`) & CSV generation, audit log recording |
| `test_e2e_workflow.py` | `test_complete_11_step_demonstration_workflow` | PASSED | Full 11-step workflow across Core, Forensics, Custody, OSINT, Reporting, Timeline |

## 2. Live HTTP & Frontend Build Verification

- **Frontend TypeScript + Vite Build** (`npm --prefix frontend run build`): **PASSED** (`tsc -b && vite build`, 2044 modules transformed in 4.71s).
- **Live Uvicorn + `scripts/run_demo.py`**: **PASSED** — all 11 HTTP steps executed cleanly against a live `uvicorn` instance (`TOI-2026-0003`, `EVD-2026-0006`, `EXM-2026-0002`, `OSINT-TASK-2026-0002`, `RPT-2026-0002`).

## 3. Feature Implementation Status Matrix

| Capability | Status | Notes |
|---|---|---|
| Auth, Sessions, RBAC, Audit Logs | **Fully implemented and tested** | PBKDF2-SHA256, HS256 JWT, `UserSession`, 4 roles, `AuditLog` |
| TOI Core Investigation Engine | **Fully implemented and tested** | CRUD, status workflow, assignments, notes, unified workspace |
| Digital Evidence & Chain of Custody | **Fully implemented and tested** | SHA-256 baseline/verify, tamper detection, append-only `COC` ledger |
| ForensicLens Image (ELA, pHash, Duplicates) | **Fully implemented and tested** | Derived ELA PNGs stored separately from immutable originals |
| ForensicLens Video (MP4/AVI/MOV, Keyframes) | **Fully implemented and tested** | OpenCV metadata, thumbnail, keyframes with timestamps, duplicate frames |
| ForensicLens Document & OCR | **Fully implemented and tested** | PDF/TXT/CSV/JSON + near-duplicate detection; OCR uses host Tesseract/WinRT when installed, else reports `UNAVAILABLE` |
| TOI Intelligence (Entities, Correlation, Graph, Timeline, Reviews) | **Fully implemented and tested** | Entity normalisation, TF-IDF + identifier + visual + temporal leads, NetworkX graph, review queue |
| OSINT Curated Demo & URL Snapshots | **Fully implemented and tested** | Curated synthetic dataset + duplicate-checked `SourceSnapshot` |
| External Live OSINT (DuckDuckGo / RDAP / SerpAPI / Bing) | **Partially implemented / Configurable** | DuckDuckGo/RDAP disabled by default (`OSINT_ALLOW_LIVE_QUERIES=false`); SerpAPI/Bing require user API keys |
| Research Evaluation Framework | **Fully implemented and tested** | Executes controlled synthetic ground-truth benchmarks and records actual metrics |
| Docker Compose PostgreSQL Stack | **Implemented (Not executed locally)** | `docker-compose.yml` & Dockerfiles provided; `docker` CLI not installed on this Windows host |
