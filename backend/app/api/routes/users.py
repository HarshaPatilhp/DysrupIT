from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, record_audit_log
from app.core.rbac import ROLE_ADMIN
from app.core.security import hash_password
from app.database import get_db
from app.models.auth import Role, SystemSetting, User
from app.schemas.auth import (
    RoleOut,
    SystemSettingOut,
    SystemSettingUpdate,
    UserBrief,
    UserCreate,
    UserOut,
    UserUpdate,
)

router = APIRouter(tags=["Users, Roles & Settings"])


@router.get("/api/users/directory", response_model=list[UserBrief])
def list_user_directory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Minimal active user directory for investigation assignments and custody transfers."""
    users = db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name.asc())).all()
    return [UserBrief.from_user(u) for u in users]


@router.get("/api/users", response_model=list[UserOut])
def list_users(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [UserOut.from_user(u) for u in users]


@router.post("/api/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(User).where((User.username == payload.username) | (User.email == payload.email))
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already registered.",
        )

    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role specified.")

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        department=payload.department,
        is_active=True,
        is_synthetic=False,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        action="USER_CREATED",
        resource_type="user",
        resource_id=user.username,
        actor=current_user,
        details={"role": role.name, "email": user.email},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return UserOut.from_user(user)


@router.patch("/api/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    changes = {}
    if payload.full_name is not None:
        user.full_name = payload.full_name
        changes["full_name"] = payload.full_name
    if payload.email is not None:
        conflict = db.scalar(select(User).where(User.email == payload.email, User.id != user.id))
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use.")
        user.email = payload.email
        changes["email"] = payload.email
    if payload.department is not None:
        user.department = payload.department
        changes["department"] = payload.department
    if payload.role_name is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role_name))
        if not role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Role not found.")
        user.role_id = role.id
        changes["role"] = role.name
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate yourself.")
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
        changes["password_reset"] = True

    record_audit_log(
        db,
        action="USER_UPDATED",
        resource_type="user",
        resource_id=user.username,
        actor=current_user,
        details=changes,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return UserOut.from_user(user)


@router.get("/api/roles", response_model=list[RoleOut])
def list_roles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Role).order_by(Role.id.asc())).all())


@router.get("/api/settings/public")
def get_public_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Non-sensitive policy parameters visible to authenticated users."""
    rows = db.scalars(select(SystemSetting).where(SystemSetting.is_sensitive.is_(False))).all()
    return {row.setting_key: row.setting_value for row in rows}


@router.get("/api/settings", response_model=list[SystemSettingOut])
def list_system_settings(
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(SystemSetting).order_by(SystemSetting.setting_key.asc())).all()
    out = []
    for row in rows:
        item = SystemSettingOut.model_validate(row)
        if row.is_sensitive and row.setting_value:
            item.setting_value = "********"
        out.append(item)
    return out


@router.patch("/api/settings/{setting_key}", response_model=SystemSettingOut)
def update_system_setting(
    setting_key: str,
    payload: SystemSettingUpdate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN])),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == setting_key))
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System setting not found.")

    row.setting_value = payload.setting_value
    row.updated_by_id = current_user.id

    record_audit_log(
        db,
        action="SYSTEM_SETTING_UPDATED",
        resource_type="setting",
        resource_id=setting_key,
        actor=current_user,
        details={"value": "********" if row.is_sensitive else payload.setting_value},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    res = SystemSettingOut.model_validate(row)
    if row.is_sensitive and row.setting_value:
        res.setting_value = "********"
    return res
