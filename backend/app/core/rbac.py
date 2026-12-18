from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import SystemSetting, User
from app.models.investigation import Investigation, InvestigationAssignment


ROLE_ADMIN = "ADMIN"
ROLE_INVESTIGATOR = "INVESTIGATOR"
ROLE_ANALYST = "ANALYST"
ROLE_VIEWER = "VIEWER"

ALL_ROLES = {ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST, ROLE_VIEWER}


def get_user_role_name(user: User) -> str:
    return user.role.name.upper() if user.role else ROLE_VIEWER


def get_accessible_investigation_ids(db: Session, user: User) -> list[int] | None:
    """Return None if user has unrestricted investigation access (ADMIN), else list of accessible IDs."""
    role = get_user_role_name(user)
    if role == ROLE_ADMIN:
        return None
    assigned_ids = set(
        db.scalars(
            select(InvestigationAssignment.investigation_id).where(
                InvestigationAssignment.user_id == user.id
            )
        ).all()
    )
    owned_ids = set(
        db.scalars(
            select(Investigation.id).where(
                (Investigation.created_by_id == user.id)
                | (Investigation.lead_investigator_id == user.id)
            )
        ).all()
    )
    return sorted(assigned_ids | owned_ids)


def ensure_investigation_access(
    db: Session,
    user: User,
    investigation_id: int,
    *,
    require_write: bool = False,
) -> Investigation:
    inv = db.get(Investigation, investigation_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found.")

    role = get_user_role_name(user)
    if require_write and role == ROLE_VIEWER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer role has read-only permissions.",
        )

    if role == ROLE_ADMIN:
        return inv

    accessible = get_accessible_investigation_ids(db, user)
    if accessible is not None and inv.id not in accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this investigation.",
        )
    return inv


def can_download_raw_evidence(db: Session, user: User) -> bool:
    role = get_user_role_name(user)
    if role != ROLE_VIEWER:
        return True
    setting = db.scalar(
        select(SystemSetting).where(SystemSetting.setting_key == "viewer_can_download_raw_evidence")
    )
    if setting:
        return setting.setting_value.strip().lower() in {"1", "true", "yes"}
    return False
