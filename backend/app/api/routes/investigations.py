from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, notify_user, record_audit_log
from app.core.ids import generate_sequence_code
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
    get_accessible_investigation_ids,
    get_user_role_name,
)
from app.database import get_db
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence, ForensicExamination, ForensicFinding
from app.models.investigation import Investigation, InvestigationAssignment, InvestigationNote
from app.models.osint import OSINTFinding, OSINTTask
from app.models.report import Report
from app.schemas.auth import UserBrief
from app.schemas.investigation import (
    AssignmentCreate,
    AssignmentOut,
    InvestigationCreate,
    InvestigationDetailOut,
    InvestigationListItem,
    InvestigationNoteCreate,
    InvestigationNoteOut,
    InvestigationUpdate,
    TimelineEventOut,
)
from app.services.serializers import (
    serialize_assignment,
    serialize_custody_event,
    serialize_evidence,
    serialize_examination,
    serialize_forensic_finding,
    serialize_investigation_list_item,
    serialize_note,
    serialize_osint_finding,
    serialize_osint_task,
    serialize_report,
)

router = APIRouter(prefix="/api/investigations", tags=["Investigations"])


def _build_timeline(db: Session, inv: Investigation) -> list[TimelineEventOut]:
    events: list[TimelineEventOut] = [
        TimelineEventOut(
            timestamp=inv.created_at,
            domain="INVESTIGATION",
            event_type="CREATED",
            title=f"Investigation {inv.investigation_code} opened",
            description=f"{inv.title} (Priority: {inv.priority}, Status: {inv.status})",
            actor_name=inv.created_by.full_name if inv.created_by else "System",
            reference_code=inv.investigation_code,
            epistemic_label="SYNTHETIC_CASE" if inv.is_synthetic else "CASE_EVENT",
        )
    ]

    for note in db.scalars(select(InvestigationNote).where(InvestigationNote.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=note.created_at,
                domain="NOTE",
                event_type=note.note_type,
                title=f"Investigator Note ({note.note_type})",
                description=note.content[:240],
                actor_name=note.author.full_name if note.author else "System",
                reference_code=f"NOTE-{note.id}",
                epistemic_label="VERIFIED_FACT" if note.is_verified_fact else "INVESTIGATOR_NOTE",
            )
        )

    for coc in db.scalars(select(ChainOfCustodyEvent).where(ChainOfCustodyEvent.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=coc.created_at,
                domain="CUSTODY",
                event_type=coc.event_type,
                title=f"Custody {coc.event_type}: {coc.evidence.evidence_code if coc.evidence else coc.evidence_id}",
                description=coc.notes,
                actor_name=coc.actor.full_name if coc.actor else "System",
                reference_code=coc.event_code,
                epistemic_label=f"INTEGRITY_{coc.integrity_status.upper()}",
            )
        )

    for ex in db.scalars(select(ForensicExamination).where(ForensicExamination.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=ex.started_at,
                domain="FORENSIC",
                event_type="EXAMINATION",
                title=f"Forensic Examination {ex.exam_code} ({ex.status})",
                description=ex.summary or ex.examiner_observations or "Static forensic metadata inspection performed.",
                actor_name=ex.examiner.full_name if ex.examiner else "System",
                reference_code=ex.exam_code,
                epistemic_label="FORENSIC_EXAM",
            )
        )

    for task in db.scalars(select(OSINTTask).where(OSINTTask.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=task.created_at,
                domain="OSINT",
                event_type="RESEARCH_TASK",
                title=f"OSINT Task {task.task_code} ({task.execution_mode})",
                description=f"Query: '{task.query}' -> {task.result_count} retrieved items",
                actor_name=task.created_by.full_name if task.created_by else "System",
                reference_code=task.task_code,
                epistemic_label=task.execution_mode,
            )
        )

    for fnd in db.scalars(select(OSINTFinding).where(OSINTFinding.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=fnd.collection_timestamp,
                domain="OSINT",
                event_type="FINDING",
                title=f"OSINT Finding {fnd.finding_code}: {fnd.title[:80]}",
                description=f"Source: {fnd.source_name} | Verification: {fnd.verification_status}",
                actor_name=fnd.created_by.full_name if fnd.created_by else "System",
                reference_code=fnd.finding_code,
                epistemic_label=f"{fnd.origin_type}:{fnd.verification_status}",
            )
        )

    for rpt in db.scalars(select(Report).where(Report.investigation_id == inv.id)).all():
        events.append(
            TimelineEventOut(
                timestamp=rpt.generated_at,
                domain="REPORT",
                event_type=f"EXPORT_{rpt.format}",
                title=f"Report {rpt.report_code} generated ({rpt.format})",
                description=rpt.title,
                actor_name=rpt.generated_by.full_name if rpt.generated_by else "System",
                reference_code=rpt.report_code,
                epistemic_label="REPORT_ARTIFACT",
            )
        )

    events.sort(key=lambda e: e.timestamp, reverse=True)
    return events


@router.get("", response_model=list[InvestigationListItem])
def list_investigations(
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Investigation).order_by(desc(Investigation.updated_at))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(Investigation.id.in_(accessible))
    if status_filter:
        stmt = stmt.where(Investigation.status == status_filter)
    if priority:
        stmt = stmt.where(Investigation.priority == priority)
    if category:
        stmt = stmt.where(Investigation.category == category)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Investigation.title.ilike(like)
            | Investigation.investigation_code.ilike(like)
            | Investigation.description.ilike(like)
        )
    rows = db.scalars(stmt).all()
    return [serialize_investigation_list_item(db, inv) for inv in rows]


@router.post("", response_model=InvestigationDetailOut, status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: InvestigationCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR])),
    db: Session = Depends(get_db),
):
    lead_id = payload.lead_investigator_id or current_user.id
    lead_user = db.get(User, lead_id)
    if not lead_user or not lead_user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lead investigator user not found or inactive.")

    code = generate_sequence_code(db, Investigation, Investigation.investigation_code, "TOI")
    inv = Investigation(
        investigation_code=code,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        priority=payload.priority,
        status=payload.status,
        progress_percent=10 if payload.status == "New" else 25,
        summary=payload.summary.strip(),
        created_by_id=current_user.id,
        lead_investigator_id=lead_user.id,
        is_synthetic=payload.is_synthetic,
    )
    db.add(inv)
    db.flush()

    assigned_users = {current_user.id: "Creator / Investigator", lead_user.id: "Lead Investigator"}
    for uid, arole in assigned_users.items():
        db.add(
            InvestigationAssignment(
                investigation_id=inv.id,
                user_id=uid,
                assignment_role=arole,
                assigned_by_id=current_user.id,
            )
        )
        if uid != current_user.id:
            notify_user(
                db,
                user_id=uid,
                title=f"Assigned to {inv.investigation_code}",
                message=f"You have been assigned as {arole} on '{inv.title}'.",
                severity="info",
                link_path=f"/investigations/{inv.id}",
            )

    record_audit_log(
        db,
        action="INVESTIGATION_CREATED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"title": inv.title, "priority": inv.priority, "status": inv.status},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_investigation(inv.id, current_user=current_user, db=db)


@router.get("/{investigation_id}", response_model=InvestigationDetailOut)
def get_investigation(
    investigation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    assignments = db.scalars(
        select(InvestigationAssignment).where(InvestigationAssignment.investigation_id == inv.id)
    ).all()
    notes = db.scalars(
        select(InvestigationNote)
        .where(InvestigationNote.investigation_id == inv.id)
        .order_by(desc(InvestigationNote.created_at))
    ).all()
    evidence_count = len(db.scalars(select(Evidence.id).where(Evidence.investigation_id == inv.id)).all())
    task_count = len(db.scalars(select(OSINTTask.id).where(OSINTTask.investigation_id == inv.id)).all())
    finding_count = len(db.scalars(select(OSINTFinding.id).where(OSINTFinding.investigation_id == inv.id)).all())
    report_count = len(db.scalars(select(Report.id).where(Report.investigation_id == inv.id)).all())

    return InvestigationDetailOut(
        id=inv.id,
        investigation_code=inv.investigation_code,
        title=inv.title,
        description=inv.description,
        category=inv.category,
        priority=inv.priority,
        status=inv.status,
        progress_percent=inv.progress_percent,
        summary=inv.summary,
        conclusion=inv.conclusion,
        is_synthetic=inv.is_synthetic,
        created_by=UserBrief.from_user(inv.created_by),
        lead_investigator=UserBrief.from_user(inv.lead_investigator) if inv.lead_investigator else None,
        assignments=[serialize_assignment(a) for a in assignments],
        notes=[serialize_note(n) for n in notes],
        evidence_count=evidence_count,
        osint_task_count=task_count,
        osint_finding_count=finding_count,
        report_count=report_count,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
        closed_at=inv.closed_at,
    )


@router.patch("/{investigation_id}", response_model=InvestigationDetailOut)
def update_investigation(
    investigation_id: int,
    payload: InvestigationUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    role = get_user_role_name(current_user)
    if role == ROLE_ANALYST and (payload.title is not None or payload.lead_investigator_id is not None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Analysts cannot change investigation title or lead investigator assignment.",
        )

    changes = {}
    if payload.title is not None:
        inv.title = payload.title.strip()
        changes["title"] = inv.title
    if payload.description is not None:
        inv.description = payload.description.strip()
        changes["description"] = "updated"
    if payload.category is not None:
        inv.category = payload.category.strip()
        changes["category"] = inv.category
    if payload.priority is not None:
        inv.priority = payload.priority
        changes["priority"] = payload.priority
    if payload.status is not None:
        old_status = inv.status
        inv.status = payload.status
        changes["status"] = f"{old_status} -> {payload.status}"
        if payload.status == "Closed":
            inv.closed_at = datetime.now(timezone.utc)
            if payload.progress_percent is None:
                inv.progress_percent = 100
        if payload.status == "Escalated" and old_status != "Escalated":
            admins = db.scalars(select(User).join(User.role).where(User.is_active.is_(True))).all()
            for u in admins:
                if u.role.name == ROLE_ADMIN or u.id == inv.lead_investigator_id:
                    notify_user(
                        db,
                        user_id=u.id,
                        title=f"Case Escalated: {inv.investigation_code}",
                        message=f"{inv.title} was escalated by {current_user.full_name}.",
                        severity="critical",
                        link_path=f"/investigations/{inv.id}",
                    )
    if payload.progress_percent is not None:
        inv.progress_percent = payload.progress_percent
        changes["progress_percent"] = payload.progress_percent
    if payload.lead_investigator_id is not None:
        lead = db.get(User, payload.lead_investigator_id)
        if not lead or not lead.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lead investigator not found.")
        inv.lead_investigator_id = lead.id
        changes["lead_investigator_id"] = lead.id
        existing_assign = db.scalar(
            select(InvestigationAssignment).where(
                InvestigationAssignment.investigation_id == inv.id,
                InvestigationAssignment.user_id == lead.id,
            )
        )
        if not existing_assign:
            db.add(
                InvestigationAssignment(
                    investigation_id=inv.id,
                    user_id=lead.id,
                    assignment_role="Lead Investigator",
                    assigned_by_id=current_user.id,
                )
            )
    if payload.summary is not None:
        inv.summary = payload.summary
        changes["summary"] = "updated"
    if payload.conclusion is not None:
        inv.conclusion = payload.conclusion
        changes["conclusion"] = "updated"

    record_audit_log(
        db,
        action="INVESTIGATION_UPDATED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details=changes,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_investigation(inv.id, current_user=current_user, db=db)


@router.post("/{investigation_id}/assignments", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
def add_assignment(
    investigation_id: int,
    payload: AssignmentCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    target = db.get(User, payload.user_id)
    if not target or not target.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found or inactive.")

    existing = db.scalar(
        select(InvestigationAssignment).where(
            InvestigationAssignment.investigation_id == inv.id,
            InvestigationAssignment.user_id == target.id,
        )
    )
    if existing:
        existing.assignment_role = payload.assignment_role
        db.commit()
        db.refresh(existing)
        return serialize_assignment(existing)

    assignment = InvestigationAssignment(
        investigation_id=inv.id,
        user_id=target.id,
        assignment_role=payload.assignment_role,
        assigned_by_id=current_user.id,
    )
    db.add(assignment)
    notify_user(
        db,
        user_id=target.id,
        title=f"Assigned to {inv.investigation_code}",
        message=f"Assigned as {payload.assignment_role} to '{inv.title}'.",
        severity="info",
        link_path=f"/investigations/{inv.id}",
    )
    record_audit_log(
        db,
        action="INVESTIGATION_USER_ASSIGNED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"assigned_username": target.username, "role": payload.assignment_role},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(assignment)
    return serialize_assignment(assignment)


@router.delete("/{investigation_id}/assignments/{user_id}")
def remove_assignment(
    investigation_id: int,
    user_id: int,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    row = db.scalar(
        select(InvestigationAssignment).where(
            InvestigationAssignment.investigation_id == inv.id,
            InvestigationAssignment.user_id == user_id,
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found.")
    db.delete(row)
    record_audit_log(
        db,
        action="INVESTIGATION_USER_UNASSIGNED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"unassigned_user_id": user_id},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {"message": "Assignment removed."}


@router.post("/{investigation_id}/notes", response_model=InvestigationNoteOut, status_code=status.HTTP_201_CREATED)
def add_note(
    investigation_id: int,
    payload: InvestigationNoteCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    note = InvestigationNote(
        investigation_id=inv.id,
        author_id=current_user.id,
        note_type=payload.note_type,
        content=payload.content.strip(),
        is_verified_fact=payload.is_verified_fact,
    )
    db.add(note)
    db.flush()
    record_audit_log(
        db,
        action="INVESTIGATION_NOTE_ADDED",
        resource_type="investigation_note",
        resource_id=str(note.id),
        actor=current_user,
        investigation_id=inv.id,
        details={"note_type": note.note_type, "is_verified_fact": note.is_verified_fact},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(note)
    return serialize_note(note)


@router.get("/{investigation_id}/timeline", response_model=list[TimelineEventOut])
def get_timeline(
    investigation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    return _build_timeline(db, inv)


@router.get("/{investigation_id}/workspace")
def get_unified_workspace(
    investigation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Unified TOI + Forensics + OSINT + Reports + Timeline payload for the Investigation Detail Workspace."""
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    detail = get_investigation(inv.id, current_user=current_user, db=db)

    evidence_rows = db.scalars(
        select(Evidence).where(Evidence.investigation_id == inv.id).order_by(desc(Evidence.upload_timestamp))
    ).all()
    exam_rows = db.scalars(
        select(ForensicExamination)
        .where(ForensicExamination.investigation_id == inv.id)
        .order_by(desc(ForensicExamination.started_at))
    ).all()
    finding_rows = db.scalars(
        select(ForensicFinding)
        .where(ForensicFinding.investigation_id == inv.id)
        .order_by(desc(ForensicFinding.created_at))
    ).all()
    task_rows = db.scalars(
        select(OSINTTask).where(OSINTTask.investigation_id == inv.id).order_by(desc(OSINTTask.created_at))
    ).all()
    osint_rows = db.scalars(
        select(OSINTFinding)
        .where(OSINTFinding.investigation_id == inv.id)
        .order_by(desc(OSINTFinding.collection_timestamp))
    ).all()
    report_rows = db.scalars(
        select(Report).where(Report.investigation_id == inv.id).order_by(desc(Report.generated_at))
    ).all()
    custody_rows = db.scalars(
        select(ChainOfCustodyEvent)
        .where(ChainOfCustodyEvent.investigation_id == inv.id)
        .order_by(desc(ChainOfCustodyEvent.created_at))
        .limit(30)
    ).all()

    return {
        "investigation": detail,
        "evidence": [serialize_evidence(e) for e in evidence_rows],
        "forensic_examinations": [serialize_examination(ex) for ex in exam_rows],
        "forensic_findings": [serialize_forensic_finding(ff) for ff in finding_rows],
        "osint_tasks": [serialize_osint_task(t) for t in task_rows],
        "osint_findings": [serialize_osint_finding(o) for o in osint_rows],
        "reports": [serialize_report(r) for r in report_rows],
        "custody_events": [serialize_custody_event(c) for c in custody_rows],
        "timeline": _build_timeline(db, inv),
    }
