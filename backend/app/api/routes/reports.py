from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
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
from app.core.storage import compute_sha256, get_storage_backend
from app.database import get_db
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence, ForensicExamination, ForensicFinding
from app.models.intelligence import (
    CandidateRelationship,
    ExtractedEntity,
    ProcessingJob,
    RelationshipReview,
)
from app.models.investigation import InvestigationAssignment, InvestigationNote
from app.models.osint import OSINTFinding
from app.models.report import Report
from app.schemas.report import ReportCreate, ReportOut
from app.services.report_generator import build_investigation_report_csv, build_investigation_report_pdf
from app.services.serializers import serialize_report

router = APIRouter(prefix="/api/reports", tags=["Investigation Reports"])


@router.get("", response_model=list[ReportOut])
def list_reports(
    investigation_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Report).order_by(desc(Report.generated_at))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(Report.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(Report.investigation_id == investigation_id)
    rows = db.scalars(stmt).all()
    return [serialize_report(r) for r in rows]


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, payload.investigation_id, require_write=True)
    report_code = generate_sequence_code(db, Report, Report.report_code, "RPT")
    title = payload.title.strip() or f"{inv.investigation_code} Investigation Summary Report"

    assignments = list(
        db.scalars(select(InvestigationAssignment).where(InvestigationAssignment.investigation_id == inv.id)).all()
    )
    evidence_items = list(
        db.scalars(select(Evidence).where(Evidence.investigation_id == inv.id).order_by(Evidence.id.asc())).all()
    )
    examinations = list(
        db.scalars(
            select(ForensicExamination)
            .where(ForensicExamination.investigation_id == inv.id)
            .order_by(ForensicExamination.id.asc())
        ).all()
    )
    forensic_findings = list(
        db.scalars(
            select(ForensicFinding)
            .where(ForensicFinding.investigation_id == inv.id)
            .order_by(ForensicFinding.id.asc())
        ).all()
    )
    custody_events = list(
        db.scalars(
            select(ChainOfCustodyEvent)
            .where(ChainOfCustodyEvent.investigation_id == inv.id)
            .order_by(desc(ChainOfCustodyEvent.created_at))
        ).all()
    )
    osint_findings = list(
        db.scalars(
            select(OSINTFinding)
            .where(OSINTFinding.investigation_id == inv.id)
            .order_by(OSINTFinding.id.asc())
        ).all()
    )
    notes = list(
        db.scalars(
            select(InvestigationNote)
            .where(InvestigationNote.investigation_id == inv.id)
            .order_by(desc(InvestigationNote.created_at))
        ).all()
    )
    extracted_entities = list(
        db.scalars(select(ExtractedEntity).where(ExtractedEntity.investigation_id == inv.id)).all()
    )
    candidate_relationships = list(
        db.scalars(select(CandidateRelationship).where(CandidateRelationship.investigation_id == inv.id)).all()
    )
    relationship_reviews = list(
        db.scalars(
            select(RelationshipReview)
            .where(RelationshipReview.investigation_id == inv.id)
            .order_by(desc(RelationshipReview.created_at))
        ).all()
    )
    processing_jobs = list(
        db.scalars(
            select(ProcessingJob)
            .where(ProcessingJob.investigation_id == inv.id)
            .order_by(desc(ProcessingJob.created_at))
        ).all()
    )

    if payload.format == "PDF":
        content = build_investigation_report_pdf(
            report_code=report_code,
            title=title,
            investigation=inv,
            assignments=assignments,
            evidence_items=evidence_items,
            examinations=examinations,
            forensic_findings=forensic_findings,
            custody_events=custody_events,
            osint_findings=osint_findings,
            notes=notes,
            generated_by_name=current_user.full_name,
            include_unverified=payload.include_unverified,
            extracted_entities=extracted_entities,
            candidate_relationships=candidate_relationships,
            relationship_reviews=relationship_reviews,
            processing_jobs=processing_jobs,
        )
        ext = "pdf"
    else:
        content = build_investigation_report_csv(
            report_code=report_code,
            investigation=inv,
            evidence_items=evidence_items,
            forensic_findings=forensic_findings,
            osint_findings=osint_findings,
            custody_events=custody_events,
            notes=notes,
            include_unverified=payload.include_unverified,
            extracted_entities=extracted_entities,
            candidate_relationships=candidate_relationships,
            relationship_reviews=relationship_reviews,
        )
        ext = "csv"

    sha256_hash = compute_sha256(content)
    storage = get_storage_backend()
    storage_key = storage.save_derived("reports", f"{report_code}.{ext}", content)

    snapshot = {
        "evidence_count": len(evidence_items),
        "verified_evidence_count": sum(1 for e in evidence_items if e.integrity_status == "Verified"),
        "forensic_findings_count": len(forensic_findings),
        "osint_findings_count": len(osint_findings),
        "verified_osint_count": sum(1 for o in osint_findings if o.verification_status == "Verified"),
        "custody_events_count": len(custody_events),
    }

    report = Report(
        report_code=report_code,
        investigation_id=inv.id,
        title=title,
        format=payload.format,
        storage_key=storage_key,
        sha256_hash=sha256_hash,
        include_unverified=payload.include_unverified,
        summary_snapshot=snapshot,
        generated_by_id=current_user.id,
    )
    db.add(report)
    db.flush()

    record_audit_log(
        db,
        action="REPORT_GENERATED",
        resource_type="report",
        resource_id=report.report_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"format": report.format, "sha256": sha256_hash, "snapshot": snapshot},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(report)
    return serialize_report(report)


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    ensure_investigation_access(db, current_user, report.investigation_id, require_write=False)

    storage = get_storage_backend()
    try:
        content = storage.read_derived(report.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report artifact missing from storage.") from exc

    media = "application/pdf" if report.format == "PDF" else "text/csv"
    ext = "pdf" if report.format == "PDF" else "csv"

    record_audit_log(
        db,
        action="REPORT_DOWNLOADED",
        resource_type="report",
        resource_id=report.report_code,
        actor=current_user,
        investigation_id=report.investigation_id,
        details={"format": report.format},
        ip_address=extract_client_ip(request),
    )
    db.commit()

    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{report.report_code}.{ext}"',
            "X-Report-SHA256": report.sha256_hash,
        },
    )
