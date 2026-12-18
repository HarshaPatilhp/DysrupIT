from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rbac import get_accessible_investigation_ids
from app.database import get_db
from app.models.auth import AuditLog, Notification, User
from app.models.forensic import Evidence, ForensicFinding
from app.models.investigation import Investigation
from app.models.osint import OSINTFinding, OSINTTask
from app.models.report import Report
from app.schemas.auth import NotificationOut
from app.schemas.dashboard import DashboardOverviewOut, GlobalSearchHit
from app.services.serializers import serialize_investigation_list_item

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard & Search"])


@router.get("/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None and not accessible:
        return DashboardOverviewOut(
            total_investigations=0,
            active_investigations=0,
            escalated_investigations=0,
            closed_investigations=0,
            total_evidence=0,
            verified_integrity_count=0,
            integrity_rate_percent=100.0,
            pending_forensic_exams=0,
            total_osint_tasks=0,
            total_osint_findings=0,
            osint_pending_verification=0,
            total_reports=0,
            investigations_by_status=[],
            investigations_by_priority=[],
            evidence_by_category=[],
            osint_by_verification=[],
            recent_investigations=[],
            recent_activity=[],
        )

    inv_stmt = select(Investigation).order_by(desc(Investigation.updated_at))
    ev_stmt = select(Evidence)
    task_stmt = select(OSINTTask)
    fnd_stmt = select(OSINTFinding)
    rpt_stmt = select(Report)
    audit_stmt = select(AuditLog).order_by(desc(AuditLog.created_at)).limit(12)

    if accessible is not None:
        inv_stmt = inv_stmt.where(Investigation.id.in_(accessible))
        ev_stmt = ev_stmt.where(Evidence.investigation_id.in_(accessible))
        task_stmt = task_stmt.where(OSINTTask.investigation_id.in_(accessible))
        fnd_stmt = fnd_stmt.where(OSINTFinding.investigation_id.in_(accessible))
        rpt_stmt = rpt_stmt.where(Report.investigation_id.in_(accessible))
        audit_stmt = (
            select(AuditLog)
            .where(AuditLog.investigation_id.in_(accessible))
            .order_by(desc(AuditLog.created_at))
            .limit(12)
        )

    investigations = db.scalars(inv_stmt).all()
    evidence_rows = db.scalars(ev_stmt).all()
    tasks = db.scalars(task_stmt).all()
    findings = db.scalars(fnd_stmt).all()
    reports = db.scalars(rpt_stmt).all()
    audits = db.scalars(audit_stmt).all()

    status_map: dict[str, int] = {}
    priority_map: dict[str, int] = {}
    for inv in investigations:
        status_map[inv.status] = status_map.get(inv.status, 0) + 1
        priority_map[inv.priority] = priority_map.get(inv.priority, 0) + 1

    ev_cat_map: dict[str, int] = {}
    verified_ev = 0
    pending_exams = 0
    for ev in evidence_rows:
        ev_cat_map[ev.category] = ev_cat_map.get(ev.category, 0) + 1
        if ev.integrity_status == "Verified":
            verified_ev += 1
        if ev.examination_status in {"Pending", "In Progress"}:
            pending_exams += 1

    osint_ver_map: dict[str, int] = {}
    osint_pending = 0
    for f in findings:
        osint_ver_map[f.verification_status] = osint_ver_map.get(f.verification_status, 0) + 1
        if f.verification_status in {"Unverified", "Pending Verification"}:
            osint_pending += 1

    total_ev = len(evidence_rows)
    integrity_rate = round((verified_ev / total_ev) * 100.0, 1) if total_ev else 100.0

    return DashboardOverviewOut(
        total_investigations=len(investigations),
        active_investigations=sum(1 for i in investigations if i.status != "Closed"),
        escalated_investigations=sum(1 for i in investigations if i.status == "Escalated"),
        closed_investigations=sum(1 for i in investigations if i.status == "Closed"),
        total_evidence=total_ev,
        verified_integrity_count=verified_ev,
        integrity_rate_percent=integrity_rate,
        pending_forensic_exams=pending_exams,
        total_osint_tasks=len(tasks),
        total_osint_findings=len(findings),
        osint_pending_verification=osint_pending,
        total_reports=len(reports),
        investigations_by_status=[{"name": k, "count": v} for k, v in status_map.items()],
        investigations_by_priority=[{"name": k, "count": v} for k, v in priority_map.items()],
        evidence_by_category=[{"name": k, "count": v} for k, v in ev_cat_map.items()],
        osint_by_verification=[{"name": k, "count": v} for k, v in osint_ver_map.items()],
        recent_investigations=[serialize_investigation_list_item(db, inv) for inv in investigations[:6]],
        recent_activity=[
            {
                "id": a.id,
                "action": a.action,
                "actor": a.actor_username,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    )


@router.get("/search", response_model=list[GlobalSearchHit])
def global_search(
    q: str = Query(..., min_length=2, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    like = f"%{q.strip()}%"
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None and not accessible:
        return []

    hits: list[GlobalSearchHit] = []

    inv_stmt = select(Investigation).where(
        Investigation.title.ilike(like)
        | Investigation.investigation_code.ilike(like)
        | Investigation.description.ilike(like)
    )
    if accessible is not None:
        inv_stmt = inv_stmt.where(Investigation.id.in_(accessible))
    for inv in db.scalars(inv_stmt.limit(8)).all():
        hits.append(
            GlobalSearchHit(
                entity_type="Investigation",
                id=inv.id,
                code=inv.investigation_code,
                title=inv.title,
                subtitle=f"{inv.status} • {inv.priority}",
                link_path=f"/investigations/{inv.id}",
                timestamp=inv.updated_at,
            )
        )

    ev_stmt = select(Evidence).where(
        Evidence.evidence_code.ilike(like)
        | Evidence.original_filename.ilike(like)
        | Evidence.description.ilike(like)
        | Evidence.sha256_hash.ilike(like)
    )
    if accessible is not None:
        ev_stmt = ev_stmt.where(Evidence.investigation_id.in_(accessible))
    for ev in db.scalars(ev_stmt.limit(8)).all():
        hits.append(
            GlobalSearchHit(
                entity_type="Evidence",
                id=ev.id,
                code=ev.evidence_code,
                title=ev.original_filename,
                subtitle=f"{ev.category} • Integrity: {ev.integrity_status}",
                link_path=f"/forensics/examinations/{ev.id}",
                timestamp=ev.upload_timestamp,
            )
        )

    ff_stmt = select(ForensicFinding).where(
        ForensicFinding.finding_code.ilike(like)
        | ForensicFinding.title.ilike(like)
        | ForensicFinding.description.ilike(like)
    )
    if accessible is not None:
        ff_stmt = ff_stmt.where(ForensicFinding.investigation_id.in_(accessible))
    for ff in db.scalars(ff_stmt.limit(6)).all():
        hits.append(
            GlobalSearchHit(
                entity_type="ForensicFinding",
                id=ff.id,
                code=ff.finding_code,
                title=ff.title,
                subtitle=f"{ff.origin_kind} • {ff.verification_status}",
                link_path=f"/forensics/examinations/{ff.evidence_id}",
                timestamp=ff.created_at,
            )
        )

    osint_stmt = select(OSINTFinding).where(
        OSINTFinding.finding_code.ilike(like)
        | OSINTFinding.title.ilike(like)
        | OSINTFinding.retrieved_info.ilike(like)
        | OSINTFinding.source_name.ilike(like)
    )
    if accessible is not None:
        osint_stmt = osint_stmt.where(OSINTFinding.investigation_id.in_(accessible))
    for fnd in db.scalars(osint_stmt.limit(8)).all():
        hits.append(
            GlobalSearchHit(
                entity_type="OSINTFinding",
                id=fnd.id,
                code=fnd.finding_code,
                title=fnd.title,
                subtitle=f"{fnd.origin_type} • {fnd.verification_status}",
                link_path=f"/investigations/{fnd.investigation_id}",
                timestamp=fnd.collection_timestamp,
            )
        )

    hits.sort(key=lambda h: h.timestamp, reverse=True)
    return hits[:20]


@router.get("/notifications", response_model=list[NotificationOut])
def get_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .limit(25)
    ).all()
    return [NotificationOut.model_validate(r) for r in rows]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.get(Notification, notif_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Notification).where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
    ).all()
    for r in rows:
        r.is_read = True
    db.commit()
    return {"marked_count": len(rows)}
