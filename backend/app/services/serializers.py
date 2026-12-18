from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.forensic import (
    ChainOfCustodyEvent,
    Evidence,
    EvidenceHash,
    ForensicExamination,
    ForensicFinding,
)
from app.models.investigation import Investigation, InvestigationAssignment, InvestigationNote
from app.models.osint import OSINTFinding, OSINTTask
from app.models.report import Report
from app.schemas.auth import UserBrief
from app.schemas.forensic import (
    CustodyEventOut,
    EvidenceHashOut,
    EvidenceOut,
    ForensicExaminationOut,
    ForensicFindingOut,
)
from app.schemas.investigation import AssignmentOut, InvestigationListItem, InvestigationNoteOut
from app.schemas.osint import LinkedEvidenceBrief, OSINTFindingOut, OSINTTaskOut
from app.schemas.report import ReportOut


def serialize_investigation_list_item(db: Session, inv: Investigation) -> InvestigationListItem:
    ev_count = db.scalar(select(func.count(Evidence.id)).where(Evidence.investigation_id == inv.id)) or 0
    osint_count = db.scalar(select(func.count(OSINTFinding.id)).where(OSINTFinding.investigation_id == inv.id)) or 0
    return InvestigationListItem(
        id=inv.id,
        investigation_code=inv.investigation_code,
        title=inv.title,
        description=inv.description,
        category=inv.category,
        priority=inv.priority,
        status=inv.status,
        progress_percent=inv.progress_percent,
        lead_investigator=UserBrief.from_user(inv.lead_investigator) if inv.lead_investigator else None,
        evidence_count=ev_count,
        osint_finding_count=osint_count,
        is_synthetic=inv.is_synthetic,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


def serialize_assignment(a: InvestigationAssignment) -> AssignmentOut:
    return AssignmentOut(
        id=a.id,
        investigation_id=a.investigation_id,
        user=UserBrief.from_user(a.user),
        assignment_role=a.assignment_role,
        assigned_by_name=a.assigned_by.full_name if a.assigned_by else None,
        assigned_at=a.assigned_at,
    )


def serialize_note(n: InvestigationNote) -> InvestigationNoteOut:
    return InvestigationNoteOut(
        id=n.id,
        investigation_id=n.investigation_id,
        note_type=n.note_type,
        content=n.content,
        is_verified_fact=n.is_verified_fact,
        author=UserBrief.from_user(n.author),
        created_at=n.created_at,
        updated_at=n.updated_at,
    )


def serialize_custody_event(ev: ChainOfCustodyEvent) -> CustodyEventOut:
    return CustodyEventOut(
        id=ev.id,
        event_code=ev.event_code,
        evidence_id=ev.evidence_id,
        evidence_code=ev.evidence.evidence_code if ev.evidence else f"EVD-{ev.evidence_id}",
        investigation_id=ev.investigation_id,
        investigation_code=(
            ev.evidence.investigation.investigation_code
            if ev.evidence and ev.evidence.investigation
            else f"TOI-{ev.investigation_id}"
        ),
        event_type=ev.event_type,
        actor_name=ev.actor.full_name if ev.actor else "System",
        actor_username=ev.actor.username if ev.actor else "system",
        from_user_name=ev.from_user.full_name if ev.from_user else None,
        to_user_name=ev.to_user.full_name if ev.to_user else None,
        sha256_snapshot=ev.sha256_snapshot,
        integrity_status=ev.integrity_status,
        notes=ev.notes,
        ip_address=ev.ip_address,
        created_at=ev.created_at,
    )


def serialize_evidence_hash(h: EvidenceHash) -> EvidenceHashOut:
    return EvidenceHashOut(
        id=h.id,
        algorithm=h.algorithm,
        hash_value=h.hash_value,
        verification_status=h.verification_status,
        checked_by_name=h.checked_by.full_name if h.checked_by else "System",
        checked_at=h.checked_at,
        notes=h.notes,
    )


def serialize_evidence(ev: Evidence) -> EvidenceOut:
    return EvidenceOut(
        id=ev.id,
        evidence_code=ev.evidence_code,
        investigation_id=ev.investigation_id,
        investigation_code=ev.investigation.investigation_code if ev.investigation else "",
        investigation_title=ev.investigation.title if ev.investigation else "",
        category=ev.category,
        description=ev.description,
        source_info=ev.source_info,
        collection_date=ev.collection_date,
        upload_timestamp=ev.upload_timestamp,
        original_filename=ev.original_filename,
        mime_type=ev.mime_type,
        file_extension=ev.file_extension,
        file_size_bytes=ev.file_size_bytes,
        sha256_hash=ev.sha256_hash,
        file_metadata_json=ev.file_metadata_json or {},
        submitted_by=UserBrief.from_user(ev.submitted_by),
        current_custodian=UserBrief.from_user(ev.current_custodian),
        examination_status=ev.examination_status,
        integrity_status=ev.integrity_status,
        last_verified_at=ev.last_verified_at,
        remarks=ev.remarks,
        is_synthetic=ev.is_synthetic,
        created_at=ev.created_at,
    )


def serialize_forensic_finding(ff: ForensicFinding) -> ForensicFindingOut:
    return ForensicFindingOut(
        id=ff.id,
        finding_code=ff.finding_code,
        examination_id=ff.examination_id,
        evidence_id=ff.evidence_id,
        investigation_id=ff.investigation_id,
        title=ff.title,
        category=ff.category,
        severity=ff.severity,
        origin_kind=ff.origin_kind,
        verification_status=ff.verification_status,
        description=ff.description,
        details_json=ff.details_json or {},
        created_by_name=ff.created_by.full_name if ff.created_by else "System",
        created_at=ff.created_at,
        updated_at=ff.updated_at,
    )


def serialize_examination(ex: ForensicExamination) -> ForensicExaminationOut:
    return ForensicExaminationOut(
        id=ex.id,
        exam_code=ex.exam_code,
        evidence_id=ex.evidence_id,
        evidence_code=ex.evidence.evidence_code if ex.evidence else "",
        original_filename=ex.evidence.original_filename if ex.evidence else "",
        investigation_id=ex.investigation_id,
        investigation_code=(
            ex.evidence.investigation.investigation_code
            if ex.evidence and ex.evidence.investigation
            else ""
        ),
        examiner=UserBrief.from_user(ex.examiner),
        status=ex.status,
        integrity_verified=ex.integrity_verified,
        extracted_metadata=ex.extracted_metadata or {},
        automated_indicators=ex.automated_indicators or {},
        examiner_observations=ex.examiner_observations,
        methodology=ex.methodology,
        summary=ex.summary,
        findings=[serialize_forensic_finding(f) for f in ex.findings],
        started_at=ex.started_at,
        completed_at=ex.completed_at,
        updated_at=ex.updated_at,
    )


def serialize_osint_task(task: OSINTTask) -> OSINTTaskOut:
    return OSINTTaskOut(
        id=task.id,
        task_code=task.task_code,
        investigation_id=task.investigation_id,
        investigation_code=task.investigation.investigation_code if task.investigation else "",
        query=task.query,
        selected_sources=list(task.selected_sources or []),
        status=task.status,
        execution_mode=task.execution_mode,
        result_count=task.result_count,
        notes=task.notes,
        created_by_name=task.created_by.full_name if task.created_by else "System",
        created_at=task.created_at,
        completed_at=task.completed_at,
    )


def serialize_osint_finding(finding: OSINTFinding) -> OSINTFindingOut:
    linked = [
        LinkedEvidenceBrief(
            link_id=lnk.id,
            evidence_id=lnk.evidence_id,
            evidence_code=lnk.evidence.evidence_code if lnk.evidence else "",
            original_filename=lnk.evidence.original_filename if lnk.evidence else "",
            link_rationale=lnk.link_rationale,
        )
        for lnk in (finding.evidence_links or [])
    ]
    return OSINTFindingOut(
        id=finding.id,
        finding_code=finding.finding_code,
        investigation_id=finding.investigation_id,
        investigation_code=finding.investigation.investigation_code if finding.investigation else "",
        task_id=finding.task_id,
        source_name=finding.source_name,
        source_url=finding.source_url,
        query_used=finding.query_used,
        origin_type=finding.origin_type,
        is_synthetic=finding.is_synthetic,
        title=finding.title,
        retrieved_info=finding.retrieved_info,
        category=finding.category,
        collection_timestamp=finding.collection_timestamp,
        publication_timestamp=finding.publication_timestamp,
        relevance_status=finding.relevance_status,
        verification_status=finding.verification_status,
        relevance_notes=finding.relevance_notes,
        investigator_remarks=finding.investigator_remarks,
        created_by_name=finding.created_by.full_name if finding.created_by else "System",
        reviewed_by_name=finding.reviewed_by.full_name if finding.reviewed_by else None,
        linked_evidence=linked,
        created_at=finding.created_at,
        updated_at=finding.updated_at,
    )


def serialize_report(rep: Report) -> ReportOut:
    return ReportOut(
        id=rep.id,
        report_code=rep.report_code,
        investigation_id=rep.investigation_id,
        investigation_code=rep.investigation.investigation_code if rep.investigation else "",
        investigation_title=rep.investigation.title if rep.investigation else "",
        title=rep.title,
        format=rep.format,
        sha256_hash=rep.sha256_hash,
        include_unverified=rep.include_unverified,
        summary_snapshot=rep.summary_snapshot or {},
        generated_by_name=rep.generated_by.full_name if rep.generated_by else "System",
        generated_at=rep.generated_at,
    )
