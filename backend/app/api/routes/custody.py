from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, notify_user, record_audit_log
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
    get_accessible_investigation_ids,
)
from app.database import get_db
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence
from app.schemas.forensic import CustodyEventOut, CustodyTransferCreate
from app.services.custody_service import append_custody_event
from app.services.serializers import serialize_custody_event

router = APIRouter(prefix="/api/chain-of-custody", tags=["Chain of Custody"])


@router.get("", response_model=list[CustodyEventOut])
def list_custody_events(
    evidence_id: Optional[int] = Query(None),
    investigation_id: Optional[int] = Query(None),
    event_type: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(150, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve append-only chain-of-custody events across authorized investigations."""
    stmt = select(ChainOfCustodyEvent).order_by(desc(ChainOfCustodyEvent.created_at))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(ChainOfCustodyEvent.investigation_id.in_(accessible))
    if evidence_id is not None:
        stmt = stmt.where(ChainOfCustodyEvent.evidence_id == evidence_id)
    if investigation_id is not None:
        stmt = stmt.where(ChainOfCustodyEvent.investigation_id == investigation_id)
    if event_type:
        stmt = stmt.where(ChainOfCustodyEvent.event_type == event_type)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            ChainOfCustodyEvent.event_code.ilike(like)
            | ChainOfCustodyEvent.notes.ilike(like)
            | ChainOfCustodyEvent.sha256_snapshot.ilike(like)
        )
    rows = db.scalars(stmt.limit(limit)).all()
    return [serialize_custody_event(c) for c in rows]


@router.post("/evidence/{evidence_id}/transfer", response_model=CustodyEventOut, status_code=status.HTTP_201_CREATED)
def transfer_custody(
    evidence_id: int,
    payload: CustodyTransferCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    recipient = db.get(User, payload.to_user_id)
    if not recipient or not recipient.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target custodian user not found or inactive.")
    if recipient.id == ev.current_custodian_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Recipient is already the current custodian.")

    previous_custodian_id = ev.current_custodian_id
    ev.current_custodian_id = recipient.id

    ip = extract_client_ip(request)
    coc_event = append_custody_event(
        db,
        evidence=ev,
        event_type="TRANSFERRED",
        actor=current_user,
        from_user_id=previous_custodian_id,
        to_user_id=recipient.id,
        notes=payload.notes.strip(),
        ip_address=ip,
    )
    notify_user(
        db,
        user_id=recipient.id,
        title=f"Custody Transferred: {ev.evidence_code}",
        message=f"{current_user.full_name} transferred custody of '{ev.original_filename}' to you.",
        severity="info",
        link_path="/forensics/custody",
    )
    record_audit_log(
        db,
        action="CUSTODY_TRANSFERRED",
        resource_type="evidence",
        resource_id=ev.evidence_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={
            "from_user_id": previous_custodian_id,
            "to_user_id": recipient.id,
            "event_code": coc_event.event_code,
        },
        ip_address=ip,
    )
    db.commit()
    db.refresh(coc_event)
    return serialize_custody_event(coc_event)
