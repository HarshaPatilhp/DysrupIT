from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.audit import record_audit_log
from app.core.ids import generate_sequence_code
from app.core.storage import StorageBackend, compute_sha256, get_storage_backend, sanitize_filename
from app.models.auth import SystemSetting, User
from app.models.forensic import Evidence, EvidenceHash
from app.models.investigation import Investigation
from app.services.custody_service import append_custody_event
from app.services.forensic_extractor import extract_safe_metadata, validate_evidence_file


def _resolve_upload_policy(db: Session) -> tuple[list[str], int]:
    settings = get_settings()
    exts = settings.allowed_extensions_list
    max_bytes = settings.max_upload_bytes

    ext_row = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == "allowed_extensions"))
    if ext_row and ext_row.setting_value.strip():
        exts = [
            x.strip().lower() if x.strip().startswith(".") else f".{x.strip().lower()}"
            for x in ext_row.setting_value.split(",")
            if x.strip()
        ]

    mb_row = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == "max_upload_mb"))
    if mb_row and mb_row.setting_value.strip().isdigit():
        max_bytes = max(1, int(mb_row.setting_value.strip())) * 1024 * 1024

    return exts, max_bytes


def register_evidence_item(
    db: Session,
    *,
    investigation: Investigation,
    submitted_by: User,
    filename: str,
    content: bytes,
    declared_mime: Optional[str],
    category: str,
    description: str,
    source_info: str,
    collection_date: datetime,
    remarks: str = "",
    is_synthetic: bool = False,
    ip_address: Optional[str] = None,
    storage: Optional[StorageBackend] = None,
) -> Evidence:
    """Validate, hash, immutably store, extract metadata, and register chain-of-custody for evidence."""
    allowed_exts, max_bytes = _resolve_upload_policy(db)
    ext, resolved_mime = validate_evidence_file(
        filename=filename,
        content=content,
        declared_mime=declared_mime,
        allowed_extensions=allowed_exts,
        max_bytes=max_bytes,
    )

    sha256_hash = compute_sha256(content)
    evidence_code = generate_sequence_code(db, Evidence, Evidence.evidence_code, "EVD")
    safe_name = sanitize_filename(filename)

    storage_backend = storage or get_storage_backend()
    storage_key = storage_backend.save_original(evidence_code, safe_name, content, sha256_hash)

    extracted_meta, _ = extract_safe_metadata(
        filename=safe_name,
        extension=ext,
        mime_type=resolved_mime,
        content=content,
        sha256_hash=sha256_hash,
    )

    now = datetime.now(timezone.utc)
    evidence = Evidence(
        evidence_code=evidence_code,
        investigation_id=investigation.id,
        category=category,
        description=description,
        source_info=source_info,
        collection_date=collection_date,
        upload_timestamp=now,
        original_filename=safe_name,
        mime_type=resolved_mime,
        file_extension=ext,
        file_size_bytes=len(content),
        sha256_hash=sha256_hash,
        storage_key=storage_key,
        file_metadata_json=extracted_meta,
        submitted_by_id=submitted_by.id,
        current_custodian_id=submitted_by.id,
        examination_status="Pending",
        integrity_status="Verified",
        last_verified_at=now,
        remarks=remarks,
        is_synthetic=is_synthetic or investigation.is_synthetic,
    )
    db.add(evidence)
    db.flush()

    baseline_hash = EvidenceHash(
        evidence_id=evidence.id,
        algorithm="SHA-256",
        hash_value=sha256_hash,
        verification_status="BASELINE",
        checked_by_id=submitted_by.id,
        checked_at=now,
        notes="Initial intake SHA-256 baseline computed upon registration.",
    )
    db.add(baseline_hash)

    append_custody_event(
        db,
        evidence=evidence,
        event_type="REGISTERED",
        actor=submitted_by,
        to_user_id=submitted_by.id,
        notes=f"Registered original file '{safe_name}' ({len(content)} bytes) from source: {source_info}.",
        ip_address=ip_address,
    )

    record_audit_log(
        db,
        action="EVIDENCE_REGISTERED",
        resource_type="evidence",
        resource_id=evidence.evidence_code,
        actor=submitted_by,
        investigation_id=investigation.id,
        details={
            "filename": safe_name,
            "sha256": sha256_hash,
            "size_bytes": len(content),
            "category": category,
        },
        ip_address=ip_address,
    )
    return evidence


def verify_evidence_integrity(
    db: Session,
    *,
    evidence: Evidence,
    actor: User,
    notes: str = "On-demand SHA-256 integrity verification.",
    ip_address: Optional[str] = None,
    storage: Optional[StorageBackend] = None,
) -> tuple[str, Optional[str], EvidenceHash]:
    """Re-read stored original bytes and compare live SHA-256 against registered baseline."""
    storage_backend = storage or get_storage_backend()
    now = datetime.now(timezone.utc)

    if not storage_backend.exists(evidence.storage_key):
        actual_hash = None
        verification_status = "MISSING"
        evidence.integrity_status = "Missing"
    else:
        raw_bytes = storage_backend.read_original(evidence.storage_key)
        actual_hash = compute_sha256(raw_bytes)
        if actual_hash == evidence.sha256_hash:
            verification_status = "MATCH"
            evidence.integrity_status = "Verified"
        else:
            verification_status = "MISMATCH"
            evidence.integrity_status = "Mismatch"

    evidence.last_verified_at = now
    hash_entry = EvidenceHash(
        evidence_id=evidence.id,
        algorithm="SHA-256",
        hash_value=actual_hash or "MISSING",
        verification_status=verification_status,
        checked_by_id=actor.id,
        checked_at=now,
        notes=notes,
    )
    db.add(hash_entry)

    append_custody_event(
        db,
        evidence=evidence,
        event_type="INTEGRITY_VERIFIED",
        actor=actor,
        integrity_status=evidence.integrity_status,
        notes=f"{notes} Result: {verification_status} (expected {evidence.sha256_hash[:12]}..., got {(actual_hash or 'MISSING')[:12]}).",
        ip_address=ip_address,
    )

    record_audit_log(
        db,
        action="EVIDENCE_INTEGRITY_VERIFIED",
        resource_type="evidence",
        resource_id=evidence.evidence_code,
        actor=actor,
        investigation_id=evidence.investigation_id,
        status="SUCCESS" if verification_status == "MATCH" else "ALERT",
        details={
            "verification_status": verification_status,
            "expected_sha256": evidence.sha256_hash,
            "actual_sha256": actual_hash,
        },
        ip_address=ip_address,
    )
    db.flush()
    return verification_status, actual_hash, hash_entry
