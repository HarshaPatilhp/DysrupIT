from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, record_audit_log
from app.core.ids import generate_sequence_code
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
    get_accessible_investigation_ids,
)
from app.core.storage import get_storage_backend
from app.database import get_db
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence, ForensicExamination, ForensicFinding
from app.models.investigation import Investigation
from app.schemas.forensic import (
    ExaminationCreateOrUpdate,
    ForensicDashboardOut,
    ForensicExaminationOut,
    ForensicFindingCreate,
    ForensicFindingOut,
    ForensicFindingUpdate,
)
from app.services.custody_service import append_custody_event
from app.services.evidence_service import verify_evidence_integrity
from app.services.forensic_extractor import extract_safe_metadata
from app.services.serializers import (
    serialize_custody_event,
    serialize_examination,
    serialize_forensic_finding,
)

router = APIRouter(prefix="/api/forensics", tags=["Forensic Analysis"])


@router.get("/dashboard", response_model=ForensicDashboardOut)
def forensic_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible = get_accessible_investigation_ids(db, current_user)
    ev_stmt = select(Evidence)
    coc_stmt = select(ChainOfCustodyEvent).order_by(desc(ChainOfCustodyEvent.created_at)).limit(12)
    if accessible is not None:
        if not accessible:
            return ForensicDashboardOut(
                total_evidence=0,
                pending_examinations=0,
                verified_integrity_count=0,
                mismatch_or_missing_count=0,
                active_investigation_evidence_count=0,
                by_category=[],
                by_examination_status=[],
                recent_custody_events=[],
            )
        ev_stmt = ev_stmt.where(Evidence.investigation_id.in_(accessible))
        coc_stmt = (
            select(ChainOfCustodyEvent)
            .where(ChainOfCustodyEvent.investigation_id.in_(accessible))
            .order_by(desc(ChainOfCustodyEvent.created_at))
            .limit(12)
        )

    all_ev = db.scalars(ev_stmt).all()
    total = len(all_ev)
    pending = sum(1 for e in all_ev if e.examination_status in {"Pending", "In Progress"})
    verified = sum(1 for e in all_ev if e.integrity_status == "Verified")
    mismatch = sum(1 for e in all_ev if e.integrity_status in {"Mismatch", "Missing"})
    active_ev = sum(1 for e in all_ev if e.investigation and e.investigation.status != "Closed")

    cat_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    for e in all_ev:
        cat_counts[e.category] = cat_counts.get(e.category, 0) + 1
        status_counts[e.examination_status] = status_counts.get(e.examination_status, 0) + 1

    recent_coc = db.scalars(coc_stmt).all()

    return ForensicDashboardOut(
        total_evidence=total,
        pending_examinations=pending,
        verified_integrity_count=verified,
        mismatch_or_missing_count=mismatch,
        active_investigation_evidence_count=active_ev,
        by_category=[{"name": k, "count": v} for k, v in sorted(cat_counts.items())],
        by_examination_status=[{"name": k, "count": v} for k, v in sorted(status_counts.items())],
        recent_custody_events=[serialize_custody_event(c) for c in recent_coc],
    )


@router.get("/examinations", response_model=list[ForensicExaminationOut])
def list_examinations(
    investigation_id: Optional[int] = Query(None),
    evidence_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ForensicExamination).order_by(desc(ForensicExamination.updated_at))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(ForensicExamination.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(ForensicExamination.investigation_id == investigation_id)
    if evidence_id is not None:
        stmt = stmt.where(ForensicExamination.evidence_id == evidence_id)
    rows = db.scalars(stmt).all()
    return [serialize_examination(ex) for ex in rows]


@router.get("/examinations/{exam_id}", response_model=ForensicExaminationOut)
def get_examination(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ex = db.get(ForensicExamination, exam_id)
    if not ex:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forensic examination not found.")
    ensure_investigation_access(db, current_user, ex.investigation_id, require_write=False)
    return serialize_examination(ex)


@router.post("/evidence/{evidence_id}/examine", response_model=ForensicExaminationOut)
def examine_evidence(
    evidence_id: int,
    payload: ExaminationCreateOrUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    ip = extract_client_ip(request)
    verification_status, _, _ = verify_evidence_integrity(
        db,
        evidence=ev,
        actor=current_user,
        notes="Pre-examination automated SHA-256 integrity verification.",
        ip_address=ip,
    )
    integrity_ok = verification_status == "MATCH"

    storage = get_storage_backend()
    if integrity_ok:
        raw_bytes = storage.read_original(ev.storage_key)
        extracted_meta, auto_indicators = extract_safe_metadata(
            filename=ev.original_filename,
            extension=ev.file_extension,
            mime_type=ev.mime_type,
            content=raw_bytes,
            sha256_hash=ev.sha256_hash,
        )
        ev.file_metadata_json = extracted_meta
    else:
        extracted_meta = ev.file_metadata_json or {}
        auto_indicators = {
            "epistemic_label": "AUTOMATED_EXTRACTION",
            "warning": f"Examination integrity check returned {verification_status}; metadata extraction skipped.",
        }

    exam = db.scalar(
        select(ForensicExamination)
        .where(ForensicExamination.evidence_id == ev.id)
        .order_by(desc(ForensicExamination.started_at))
    )
    now = datetime.now(timezone.utc)
    if not exam:
        exam = ForensicExamination(
            exam_code=generate_sequence_code(db, ForensicExamination, ForensicExamination.exam_code, "EXM"),
            evidence_id=ev.id,
            investigation_id=ev.investigation_id,
            examiner_id=current_user.id,
            status=payload.status,
            integrity_verified=integrity_ok,
            extracted_metadata=extracted_meta,
            automated_indicators=auto_indicators,
            examiner_observations=payload.examiner_observations.strip(),
            methodology=payload.methodology.strip(),
            summary=payload.summary.strip(),
            started_at=now,
            completed_at=now if payload.status in {"Completed", "Reviewed"} else None,
        )
        db.add(exam)
        db.flush()
    else:
        exam.examiner_id = current_user.id
        exam.status = payload.status
        exam.integrity_verified = integrity_ok
        exam.extracted_metadata = extracted_meta
        exam.automated_indicators = auto_indicators
        if payload.examiner_observations:
            exam.examiner_observations = payload.examiner_observations.strip()
        if payload.methodology:
            exam.methodology = payload.methodology.strip()
        if payload.summary:
            exam.summary = payload.summary.strip()
        if payload.status in {"Completed", "Reviewed"} and exam.completed_at is None:
            exam.completed_at = now

    if payload.examination_status_for_evidence:
        ev.examination_status = payload.examination_status_for_evidence
    else:
        ev.examination_status = "Examined" if payload.status in {"Completed", "Reviewed"} else "In Progress"

    append_custody_event(
        db,
        evidence=ev,
        event_type="EXAMINED",
        actor=current_user,
        notes=f"Forensic examination {exam.exam_code} recorded ({exam.status}). Integrity verified={integrity_ok}.",
        ip_address=ip,
    )
    record_audit_log(
        db,
        action="FORENSIC_EXAMINATION_RECORDED",
        resource_type="forensic_examination",
        resource_id=exam.exam_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={"evidence_code": ev.evidence_code, "status": exam.status, "integrity_verified": integrity_ok},
        ip_address=ip,
    )
    db.commit()
    db.refresh(exam)
    return serialize_examination(exam)


@router.post("/examinations/{exam_id}/findings", response_model=ForensicFindingOut, status_code=status.HTTP_201_CREATED)
def add_forensic_finding(
    exam_id: int,
    payload: ForensicFindingCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    exam = db.get(ForensicExamination, exam_id)
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forensic examination not found.")
    ensure_investigation_access(db, current_user, exam.investigation_id, require_write=True)

    finding = ForensicFinding(
        finding_code=generate_sequence_code(db, ForensicFinding, ForensicFinding.finding_code, "FFN"),
        examination_id=exam.id,
        evidence_id=exam.evidence_id,
        investigation_id=exam.investigation_id,
        title=payload.title.strip(),
        category=payload.category.strip(),
        severity=payload.severity,
        origin_kind=payload.origin_kind,
        verification_status=payload.verification_status,
        description=payload.description.strip(),
        details_json=payload.details_json,
        created_by_id=current_user.id,
    )
    db.add(finding)
    db.flush()
    record_audit_log(
        db,
        action="FORENSIC_FINDING_CREATED",
        resource_type="forensic_finding",
        resource_id=finding.finding_code,
        actor=current_user,
        investigation_id=exam.investigation_id,
        details={"origin_kind": finding.origin_kind, "severity": finding.severity},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(finding)
    return serialize_forensic_finding(finding)


@router.patch("/findings/{finding_id}", response_model=ForensicFindingOut)
def update_forensic_finding(
    finding_id: int,
    payload: ForensicFindingUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    finding = db.get(ForensicFinding, finding_id)
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forensic finding not found.")
    ensure_investigation_access(db, current_user, finding.investigation_id, require_write=True)

    if payload.verification_status is not None:
        finding.verification_status = payload.verification_status
    if payload.severity is not None:
        finding.severity = payload.severity
    if payload.description is not None:
        finding.description = payload.description.strip()

    record_audit_log(
        db,
        action="FORENSIC_FINDING_UPDATED",
        resource_type="forensic_finding",
        resource_id=finding.finding_code,
        actor=current_user,
        investigation_id=finding.investigation_id,
        details={"verification_status": finding.verification_status},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(finding)
    return serialize_forensic_finding(finding)
