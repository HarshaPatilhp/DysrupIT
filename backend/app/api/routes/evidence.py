from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, notify_user, record_audit_log
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    can_download_raw_evidence,
    ensure_investigation_access,
    get_accessible_investigation_ids,
)
from app.core.storage import get_storage_backend
from app.database import get_db
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence, EvidenceHash
from app.schemas.forensic import EvidenceDetailOut, EvidenceOut, IntegrityVerifyResponse
from app.services.custody_service import append_custody_event
from app.services.evidence_service import register_evidence_item, verify_evidence_integrity
from app.services.serializers import serialize_custody_event, serialize_evidence, serialize_evidence_hash

router = APIRouter(prefix="/api/evidence", tags=["Digital Evidence"])


@router.get("", response_model=list[EvidenceOut])
def list_evidence(
    investigation_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    examination_status: Optional[str] = Query(None),
    integrity_status: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Evidence).order_by(desc(Evidence.upload_timestamp))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(Evidence.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(Evidence.investigation_id == investigation_id)
    if category:
        stmt = stmt.where(Evidence.category == category)
    if examination_status:
        stmt = stmt.where(Evidence.examination_status == examination_status)
    if integrity_status:
        stmt = stmt.where(Evidence.integrity_status == integrity_status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Evidence.evidence_code.ilike(like)
            | Evidence.original_filename.ilike(like)
            | Evidence.description.ilike(like)
            | Evidence.sha256_hash.ilike(like)
        )
    rows = db.scalars(stmt).all()
    return [serialize_evidence(ev) for ev in rows]


@router.post("", response_model=EvidenceDetailOut, status_code=status.HTTP_201_CREATED)
async def register_evidence(
    request: Request,
    investigation_id: int = Form(...),
    category: str = Form("Document"),
    description: str = Form(...),
    source_info: str = Form(...),
    collection_date: Optional[str] = Form(None),
    remarks: str = Form(""),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    if collection_date:
        try:
            parsed_collection_dt = datetime.fromisoformat(collection_date.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid collection_date ISO format.",
            ) from exc
    else:
        parsed_collection_dt = datetime.now(timezone.utc)

    content = await file.read()
    try:
        ev = register_evidence_item(
            db,
            investigation=inv,
            submitted_by=current_user,
            filename=file.filename or "evidence.bin",
            content=content,
            declared_mime=file.content_type,
            category=category.strip(),
            description=description.strip(),
            source_info=source_info.strip(),
            collection_date=parsed_collection_dt,
            remarks=remarks.strip(),
            is_synthetic=inv.is_synthetic,
            ip_address=extract_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.commit()
    return get_evidence_detail(ev.id, current_user=current_user, db=db)


@router.get("/{evidence_id}", response_model=EvidenceDetailOut)
def get_evidence_detail(
    evidence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=False)

    hashes = db.scalars(
        select(EvidenceHash).where(EvidenceHash.evidence_id == ev.id).order_by(desc(EvidenceHash.checked_at))
    ).all()
    custody = db.scalars(
        select(ChainOfCustodyEvent)
        .where(ChainOfCustodyEvent.evidence_id == ev.id)
        .order_by(desc(ChainOfCustodyEvent.created_at))
    ).all()
    base = serialize_evidence(ev)
    return EvidenceDetailOut(
        **base.model_dump(),
        hash_history=[serialize_evidence_hash(h) for h in hashes],
        custody_events=[serialize_custody_event(c) for c in custody],
    )


@router.get("/{evidence_id}/download")
def download_evidence(
    evidence_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=False)

    if not can_download_raw_evidence(db, current_user):
        record_audit_log(
            db,
            action="EVIDENCE_DOWNLOAD_DENIED",
            resource_type="evidence",
            resource_id=ev.evidence_code,
            actor=current_user,
            investigation_id=ev.investigation_id,
            status="DENIED",
            details={"reason": "Viewer raw evidence download restricted by policy"},
            ip_address=extract_client_ip(request),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Raw evidence download is restricted for VIEWER role by security policy.",
        )

    storage = get_storage_backend()
    try:
        content = storage.read_original(ev.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original evidence binary missing from storage.") from exc

    ip = extract_client_ip(request)
    append_custody_event(
        db,
        evidence=ev,
        event_type="DOWNLOADED",
        actor=current_user,
        notes=f"Original evidence file '{ev.original_filename}' downloaded for authorized review.",
        ip_address=ip,
    )
    record_audit_log(
        db,
        action="EVIDENCE_DOWNLOADED",
        resource_type="evidence",
        resource_id=ev.evidence_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={"filename": ev.original_filename, "sha256": ev.sha256_hash},
        ip_address=ip,
    )
    db.commit()

    return Response(
        content=content,
        media_type=ev.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{ev.original_filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": ev.sha256_hash,
        },
    )


@router.post("/{evidence_id}/verify-integrity", response_model=IntegrityVerifyResponse)
def verify_integrity(
    evidence_id: int,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    verification_status, actual_hash, hash_row = verify_evidence_integrity(
        db,
        evidence=ev,
        actor=current_user,
        notes="Manual investigator/analyst integrity verification run.",
        ip_address=extract_client_ip(request),
    )

    if verification_status != "MATCH":
        admins = db.scalars(select(User).join(User.role).where(User.is_active.is_(True))).all()
        for u in admins:
            if u.role.name == ROLE_ADMIN or u.id == ev.investigation.lead_investigator_id:
                notify_user(
                    db,
                    user_id=u.id,
                    title=f"Integrity Alert: {ev.evidence_code}",
                    message=f"SHA-256 verification returned {verification_status} for '{ev.original_filename}'.",
                    severity="critical",
                    link_path=f"/forensics/examinations/{ev.id}",
                )

    db.commit()
    return IntegrityVerifyResponse(
        evidence_id=ev.id,
        evidence_code=ev.evidence_code,
        expected_sha256=ev.sha256_hash,
        actual_sha256=actual_hash,
        verification_status=verification_status,
        integrity_status=ev.integrity_status,
        checked_at=hash_row.checked_at,
        notes=hash_row.notes,
    )
