from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    get_accessible_investigation_ids,
    get_user_role_name,
)
from app.database import get_db
from app.models.auth import AuditLog, User
from app.schemas.auth import AuditLogOut

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    action: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    q: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).order_by(desc(AuditLog.created_at))
    role = get_user_role_name(current_user)
    if role != ROLE_ADMIN:
        accessible = get_accessible_investigation_ids(db, current_user) or []
        if accessible:
            stmt = stmt.where(
                AuditLog.investigation_id.in_(accessible) | (AuditLog.actor_id == current_user.id)
            )
        else:
            stmt = stmt.where(AuditLog.actor_id == current_user.id)

    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type.strip())
    if status_filter:
        stmt = stmt.where(AuditLog.status == status_filter.strip())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            AuditLog.action.ilike(like)
            | AuditLog.actor_username.ilike(like)
            | AuditLog.resource_id.ilike(like)
        )

    rows = db.scalars(stmt.limit(limit)).all()
    return [AuditLogOut.model_validate(r) for r in rows]
