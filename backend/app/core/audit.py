from typing import Any, Optional
from fastapi import Request
from sqlalchemy.orm import Session

from app.models.auth import AuditLog, Notification, User


def extract_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client:
        return request.client.host[:64]
    return None


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    actor: Optional[User] = None,
    actor_username: Optional[str] = None,
    actor_role: Optional[str] = None,
    investigation_id: Optional[int] = None,
    status: str = "SUCCESS",
    details: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_username=actor.username if actor else (actor_username or "system"),
        actor_role=(actor.role.name if actor and actor.role else (actor_role or "SYSTEM")),
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        investigation_id=investigation_id,
        status=status,
        details_json=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def notify_user(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    severity: str = "info",
    link_path: Optional[str] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title[:160],
        message=message,
        severity=severity,
        link_path=link_path,
    )
    db.add(notif)
    return notif
