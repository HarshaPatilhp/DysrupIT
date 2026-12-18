import csv
import io
import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.config import get_settings
from app.core.audit import extract_client_ip, record_audit_log
from app.core.ids import generate_sequence_code
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
    get_accessible_investigation_ids,
)
from app.database import get_db
from app.models.auth import SystemSetting, User
from app.models.forensic import Evidence
from app.models.intelligence import SourceSnapshot
from app.models.osint import EvidenceOSINTLink, OSINTFinding, OSINTSource, OSINTTask
from pydantic import BaseModel, Field
from app.services.osint_snapshot_service import collect_source_snapshot
from app.schemas.osint import (
    EvidenceLinkCreate,
    OSINTDashboardOut,
    OSINTFindingManualCreate,
    OSINTFindingOut,
    OSINTFindingUpdate,
    OSINTSourceOut,
    OSINTTaskCreate,
    OSINTTaskOut,
)
from app.services.custody_service import append_custody_event
from app.services.osint_providers import get_osint_provider
from app.services.serializers import serialize_osint_finding, serialize_osint_task

router = APIRouter(prefix="/api/osint", tags=["OSINT Intelligence"])


def _live_queries_enabled(db: Session) -> bool:
    row = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == "osint_allow_live_queries"))
    if row:
        return row.setting_value.strip().lower() in {"1", "true", "yes"}
    return get_settings().OSINT_ALLOW_LIVE_QUERIES


@router.get("/dashboard", response_model=OSINTDashboardOut)
def osint_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible = get_accessible_investigation_ids(db, current_user)
    task_stmt = select(OSINTTask).order_by(desc(OSINTTask.created_at))
    fnd_stmt = select(OSINTFinding)
    if accessible is not None:
        if not accessible:
            return OSINTDashboardOut(
                total_tasks=0,
                total_findings=0,
                pending_verification=0,
                verified_findings=0,
                relevant_findings=0,
                findings_by_source=[],
                findings_by_origin=[],
                recent_tasks=[],
            )
        task_stmt = task_stmt.where(OSINTTask.investigation_id.in_(accessible))
        fnd_stmt = fnd_stmt.where(OSINTFinding.investigation_id.in_(accessible))

    tasks = db.scalars(task_stmt).all()
    findings = db.scalars(fnd_stmt).all()

    by_source: dict[str, int] = {}
    by_origin: dict[str, int] = {}
    pending = 0
    verified = 0
    relevant = 0
    for f in findings:
        by_source[f.source_name] = by_source.get(f.source_name, 0) + 1
        by_origin[f.origin_type] = by_origin.get(f.origin_type, 0) + 1
        if f.verification_status in {"Unverified", "Pending Verification"}:
            pending += 1
        if f.verification_status == "Verified":
            verified += 1
        if f.relevance_status == "Relevant":
            relevant += 1

    return OSINTDashboardOut(
        total_tasks=len(tasks),
        total_findings=len(findings),
        pending_verification=pending,
        verified_findings=verified,
        relevant_findings=relevant,
        findings_by_source=[{"name": k, "count": v} for k, v in sorted(by_source.items())],
        findings_by_origin=[{"name": k, "count": v} for k, v in sorted(by_origin.items())],
        recent_tasks=[serialize_osint_task(t) for t in tasks[:10]],
    )


@router.get("/sources", response_model=list[OSINTSourceOut])
def list_sources(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    live_enabled = _live_queries_enabled(db)
    sources = db.scalars(select(OSINTSource).order_by(OSINTSource.id.asc())).all()
    out: list[OSINTSourceOut] = []
    for s in sources:
        item = OSINTSourceOut.model_validate(s)
        if s.is_live_provider and not live_enabled:
            item.is_enabled = False
        out.append(item)
    return out


@router.get("/providers/status")
def get_providers_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return real operational status, credential configuration, and availability of each OSINT provider."""
    live_enabled = _live_queries_enabled(db)
    sources = db.scalars(select(OSINTSource).order_by(OSINTSource.id.asc())).all()
    items = []
    for s in sources:
        if s.requires_api_key and not s.is_configured:
            status_label = "Requires configuration"
        elif s.is_live_provider and not live_enabled:
            status_label = "Disabled by policy"
        elif s.is_enabled:
            status_label = "Ready"
        else:
            status_label = "Unavailable"
        items.append(
            {
                "source_key": s.source_key,
                "name": s.name,
                "source_type": s.source_type,
                "requires_api_key": s.requires_api_key,
                "is_configured": s.is_configured,
                "is_enabled": s.is_enabled and (not s.is_live_provider or live_enabled),
                "status": status_label,
                "base_url": s.base_url,
            }
        )
    return {"live_queries_enabled": live_enabled, "providers": items}


@router.get("/tasks", response_model=list[OSINTTaskOut])
def list_tasks(
    investigation_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(OSINTTask).order_by(desc(OSINTTask.created_at))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(OSINTTask.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(OSINTTask.investigation_id == investigation_id)
    rows = db.scalars(stmt).all()
    return [serialize_osint_task(t) for t in rows]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_and_run_osint_task(
    payload: OSINTTaskCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, payload.investigation_id, require_write=True)
    if not payload.source_keys:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select at least one OSINT source.")

    live_enabled = _live_queries_enabled(db)
    timeout = get_settings().OSINT_HTTP_TIMEOUT_SECONDS
    sources_map = {
        s.source_key: s
        for s in db.scalars(select(OSINTSource).where(OSINTSource.source_key.in_(payload.source_keys))).all()
    }
    if not sources_map:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid OSINT sources matched.")

    now = datetime.now(timezone.utc)
    task = OSINTTask(
        task_code=generate_sequence_code(db, OSINTTask, OSINTTask.task_code, "OSINT-TASK"),
        investigation_id=inv.id,
        query=payload.query.strip(),
        selected_sources=list(sources_map.keys()),
        status="Running",
        execution_mode="LIVE_PUBLIC_API",
        result_count=0,
        notes=payload.notes.strip(),
        created_by_id=current_user.id,
        created_at=now,
    )
    db.add(task)
    db.flush()

    created_findings: list[OSINTFinding] = []
    warnings: list[str] = []
    used_live = False
    used_demo = False

    for key, src_row in sources_map.items():
        if src_row.requires_api_key and not src_row.is_configured:
            warnings.append(
                f"Source '{src_row.name}' requires external API credentials (not configured in .env); skipped without mocking."
            )
            continue
        if src_row.is_live_provider and not live_enabled:
            warnings.append(
                f"Live source '{src_row.name}' skipped: OSINT_ALLOW_LIVE_QUERIES is disabled in System Settings."
            )
            continue

        provider = get_osint_provider(key)
        if not provider:
            warnings.append(f"No provider handler registered for '{key}'.")
            continue

        items, err = provider.search(payload.query.strip(), timeout_seconds=timeout)
        if err:
            warnings.append(err)
        for item in items:
            if item.origin_type == "LIVE_PUBLIC_API":
                used_live = True
            else:
                used_demo = True
            fnd = OSINTFinding(
                finding_code=generate_sequence_code(db, OSINTFinding, OSINTFinding.finding_code, "OSINT-FND"),
                investigation_id=inv.id,
                task_id=task.id,
                source_id=src_row.id,
                source_name=item.source_name,
                source_url=item.source_url,
                query_used=payload.query.strip(),
                origin_type=item.origin_type,
                is_synthetic=item.is_synthetic,
                title=item.title,
                retrieved_info=item.retrieved_info,
                category=item.category,
                collection_timestamp=datetime.now(timezone.utc),
                publication_timestamp=item.publication_timestamp,
                relevance_status="Unreviewed",
                verification_status="Pending Verification",
                raw_payload_json=item.raw_payload,
                created_by_id=current_user.id,
            )
            db.add(fnd)
            db.flush()
            created_findings.append(fnd)

    if used_live:
        task.execution_mode = "LIVE_PUBLIC_API"
    else:
        task.execution_mode = "NO_RESULTS_OR_UNAVAILABLE"

    task.result_count = len(created_findings)
    if warnings and not created_findings:
        task.status = "Failed / No Results"
    elif warnings:
        task.status = "Completed with Warnings"
    else:
        task.status = "Completed"
    task.completed_at = datetime.now(timezone.utc)
    if warnings:
        task.notes = (task.notes + "\n" if task.notes else "") + "Warnings: " + " | ".join(warnings)

    record_audit_log(
        db,
        action="OSINT_TASK_EXECUTED",
        resource_type="osint_task",
        resource_id=task.task_code,
        actor=current_user,
        investigation_id=inv.id,
        details={
            "query": task.query,
            "sources": task.selected_sources,
            "execution_mode": task.execution_mode,
            "result_count": task.result_count,
            "warnings": warnings,
        },
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(task)
    return {
        "task": serialize_osint_task(task),
        "findings": [serialize_osint_finding(f) for f in created_findings],
        "warnings": warnings,
    }


@router.get("/findings/export")
def export_findings(
    investigation_id: Optional[int] = Query(None),
    format: str = Query("csv", pattern="^(csv|json)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(OSINTFinding).order_by(desc(OSINTFinding.collection_timestamp))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            rows = []
        else:
            stmt = stmt.where(OSINTFinding.investigation_id.in_(accessible))
            if investigation_id is not None:
                stmt = stmt.where(OSINTFinding.investigation_id == investigation_id)
            rows = db.scalars(stmt).all()
    else:
        if investigation_id is not None:
            stmt = stmt.where(OSINTFinding.investigation_id == investigation_id)
        rows = db.scalars(stmt).all()

    if format == "json":
        payload = [serialize_osint_finding(r).model_dump(mode="json") for r in rows]
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="toi_osint_findings.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "FindingCode",
            "InvestigationCode",
            "OriginType",
            "IsSynthetic",
            "VerificationStatus",
            "RelevanceStatus",
            "Category",
            "SourceName",
            "SourceURL",
            "QueryUsed",
            "Title",
            "RetrievedInfo",
            "CollectionTimestampUTC",
            "RelevanceNotes",
            "InvestigatorRemarks",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.finding_code,
                r.investigation.investigation_code if r.investigation else "",
                r.origin_type,
                r.is_synthetic,
                r.verification_status,
                r.relevance_status,
                r.category,
                r.source_name,
                r.source_url,
                r.query_used,
                r.title,
                r.retrieved_info,
                r.collection_timestamp.isoformat(),
                r.relevance_notes,
                r.investigator_remarks,
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="toi_osint_findings.csv"'},
    )


@router.get("/findings", response_model=list[OSINTFindingOut])
def list_findings(
    investigation_id: Optional[int] = Query(None),
    origin_type: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    relevance_status: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(OSINTFinding).order_by(desc(OSINTFinding.collection_timestamp))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(OSINTFinding.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(OSINTFinding.investigation_id == investigation_id)
    if origin_type:
        stmt = stmt.where(OSINTFinding.origin_type == origin_type)
    if verification_status:
        stmt = stmt.where(OSINTFinding.verification_status == verification_status)
    if relevance_status:
        stmt = stmt.where(OSINTFinding.relevance_status == relevance_status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            OSINTFinding.finding_code.ilike(like)
            | OSINTFinding.title.ilike(like)
            | OSINTFinding.retrieved_info.ilike(like)
            | OSINTFinding.source_name.ilike(like)
            | OSINTFinding.query_used.ilike(like)
        )
    rows = db.scalars(stmt).all()
    return [serialize_osint_finding(r) for r in rows]


@router.post("/findings/manual", response_model=OSINTFindingOut, status_code=status.HTTP_201_CREATED)
def create_manual_finding(
    payload: OSINTFindingManualCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, payload.investigation_id, require_write=True)
    fnd = OSINTFinding(
        finding_code=generate_sequence_code(db, OSINTFinding, OSINTFinding.finding_code, "OSINT-FND"),
        investigation_id=inv.id,
        task_id=payload.task_id,
        source_name=payload.source_name.strip(),
        source_url=payload.source_url.strip(),
        query_used=payload.query_used.strip(),
        origin_type="MANUAL_ENTRY",
        is_synthetic=inv.is_synthetic,
        title=payload.title.strip(),
        retrieved_info=payload.retrieved_info.strip(),
        category=payload.category.strip(),
        collection_timestamp=datetime.now(timezone.utc),
        publication_timestamp=payload.publication_timestamp,
        relevance_status="Relevant",
        verification_status="Pending Verification",
        relevance_notes=payload.relevance_notes.strip(),
        investigator_remarks=payload.investigator_remarks.strip(),
        created_by_id=current_user.id,
    )
    db.add(fnd)
    db.flush()
    record_audit_log(
        db,
        action="OSINT_MANUAL_FINDING_CREATED",
        resource_type="osint_finding",
        resource_id=fnd.finding_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"source_name": fnd.source_name, "source_url": fnd.source_url},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(fnd)
    return serialize_osint_finding(fnd)


@router.patch("/findings/{finding_id}", response_model=OSINTFindingOut)
def update_finding(
    finding_id: int,
    payload: OSINTFindingUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    fnd = db.get(OSINTFinding, finding_id)
    if not fnd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OSINT finding not found.")
    ensure_investigation_access(db, current_user, fnd.investigation_id, require_write=True)

    changes = {}
    if payload.relevance_status is not None:
        fnd.relevance_status = payload.relevance_status
        changes["relevance_status"] = payload.relevance_status
    if payload.verification_status is not None:
        fnd.verification_status = payload.verification_status
        changes["verification_status"] = payload.verification_status
    if payload.relevance_notes is not None:
        fnd.relevance_notes = payload.relevance_notes.strip()
    if payload.investigator_remarks is not None:
        fnd.investigator_remarks = payload.investigator_remarks.strip()
    if payload.category is not None:
        fnd.category = payload.category.strip()
    fnd.reviewed_by_id = current_user.id

    record_audit_log(
        db,
        action="OSINT_FINDING_REVIEWED",
        resource_type="osint_finding",
        resource_id=fnd.finding_code,
        actor=current_user,
        investigation_id=fnd.investigation_id,
        details=changes,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(fnd)
    return serialize_osint_finding(fnd)


@router.post("/findings/{finding_id}/link-evidence", response_model=OSINTFindingOut)
def link_finding_to_evidence(
    finding_id: int,
    payload: EvidenceLinkCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    fnd = db.get(OSINTFinding, finding_id)
    if not fnd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OSINT finding not found.")
    ensure_investigation_access(db, current_user, fnd.investigation_id, require_write=True)

    ev = db.get(Evidence, payload.evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    if ev.investigation_id != fnd.investigation_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Evidence and OSINT finding must belong to the same investigation.",
        )

    existing = db.scalar(
        select(EvidenceOSINTLink).where(
            EvidenceOSINTLink.evidence_id == ev.id,
            EvidenceOSINTLink.osint_finding_id == fnd.id,
        )
    )
    if existing:
        existing.link_rationale = payload.link_rationale.strip()
    else:
        db.add(
            EvidenceOSINTLink(
                investigation_id=fnd.investigation_id,
                evidence_id=ev.id,
                osint_finding_id=fnd.id,
                link_rationale=payload.link_rationale.strip(),
                linked_by_id=current_user.id,
            )
        )
        append_custody_event(
            db,
            evidence=ev,
            event_type="LINKED_TO_FINDING",
            actor=current_user,
            notes=f"Linked evidence to OSINT finding {fnd.finding_code} ({fnd.title[:60]}).",
            ip_address=extract_client_ip(request),
        )

    record_audit_log(
        db,
        action="OSINT_LINKED_TO_EVIDENCE",
        resource_type="osint_finding",
        resource_id=fnd.finding_code,
        actor=current_user,
        investigation_id=fnd.investigation_id,
        details={"evidence_code": ev.evidence_code, "rationale": payload.link_rationale},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(fnd)
    return serialize_osint_finding(fnd)


@router.delete("/links/{link_id}")
def delete_evidence_link(
    link_id: int,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    lnk = db.get(EvidenceOSINTLink, link_id)
    if not lnk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence-OSINT link not found.")
    ensure_investigation_access(db, current_user, lnk.investigation_id, require_write=True)
    db.delete(lnk)
    record_audit_log(
        db,
        action="OSINT_EVIDENCE_LINK_REMOVED",
        resource_type="evidence_osint_link",
        resource_id=str(link_id),
        actor=current_user,
        investigation_id=lnk.investigation_id,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {"message": "Link removed."}


class SourceSnapshotCreate(BaseModel):
    investigation_id: int
    source_url: str = Field(..., min_length=8, max_length=1024)
    source_type: str = Field(default="Public Web Page", max_length=48)
    manual_title: Optional[str] = Field(None, max_length=255)
    manual_text: Optional[str] = Field(None, max_length=25000)


def _serialize_snapshot(s: SourceSnapshot) -> dict:
    return {
        "id": s.id,
        "snapshot_code": s.snapshot_code,
        "investigation_id": s.investigation_id,
        "source_url": s.source_url,
        "source_title": s.source_title,
        "source_type": s.source_type,
        "retrieval_method": s.retrieval_method,
        "extracted_text": s.extracted_text[:2000],
        "content_sha256": s.content_sha256,
        "collection_timestamp": s.collection_timestamp.isoformat(),
        "source_limitations": s.source_limitations,
        "processing_status": s.processing_status,
        "verification_status": s.verification_status,
        "is_duplicate_of_id": s.is_duplicate_of_id,
        "near_duplicate_similarity": s.near_duplicate_similarity,
        "is_synthetic": s.is_synthetic,
    }


@router.get("/snapshots")
def list_source_snapshots(
    investigation_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(SourceSnapshot).order_by(desc(SourceSnapshot.collection_timestamp))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(SourceSnapshot.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(SourceSnapshot.investigation_id == investigation_id)
    rows = db.scalars(stmt).all()
    return [_serialize_snapshot(s) for s in rows]


@router.post("/snapshots", status_code=status.HTTP_201_CREATED)
def create_source_snapshot(
    payload: SourceSnapshotCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, payload.investigation_id, require_write=True)
    live_enabled = _live_queries_enabled(db)
    try:
        snap = collect_source_snapshot(
            db,
            investigation=inv,
            actor=current_user,
            source_url=payload.source_url,
            source_type=payload.source_type,
            manual_title=payload.manual_title,
            manual_text=payload.manual_text,
            allow_live_fetch=live_enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="OSINT_SNAPSHOT_COLLECTED",
        resource_type="source_snapshot",
        resource_id=snap.snapshot_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"url": snap.source_url, "duplicate_of": snap.is_duplicate_of_id},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(snap)
    return _serialize_snapshot(snap)
