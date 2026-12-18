from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.audit import extract_client_ip, record_audit_log
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models.auth import User, UserSession
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = extract_client_ip(request)
    user = db.scalar(
        select(User).where(
            (User.username == payload.username.strip()) | (User.email == payload.username.strip())
        )
    )
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="AUTH_LOGIN_FAILED",
            resource_type="auth",
            resource_id=payload.username.strip(),
            actor_username=payload.username.strip(),
            actor_role="ANONYMOUS",
            status="DENIED",
            details={"reason": "Invalid credentials"},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not user.is_active:
        record_audit_log(
            db,
            action="AUTH_LOGIN_BLOCKED",
            resource_type="auth",
            resource_id=user.username,
            actor=user,
            status="DENIED",
            details={"reason": "Account inactive"},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated. Contact an administrator.",
        )

    settings = get_settings()
    token, jti, exp_epoch = create_access_token(
        subject=str(user.id),
        role=user.role.name if user.role else "VIEWER",
        secret_key=settings.SECRET_KEY,
        expires_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    now = datetime.now(timezone.utc)
    session_row = UserSession(
        user_id=user.id,
        jti=jti,
        expires_at=now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        ip_address=ip,
        user_agent=(request.headers.get("user-agent") or "")[:255],
    )
    user.last_login_at = now
    db.add(session_row)
    record_audit_log(
        db,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=user.username,
        actor=user,
        details={"jti": jti},
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=token,
        expires_at=exp_epoch,
        user=UserOut.from_user(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jti = getattr(request.state, "current_jti", None)
    if jti:
        session_row = db.scalar(select(UserSession).where(UserSession.jti == jti))
        if session_row and session_row.revoked_at is None:
            session_row.revoked_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="AUTH_LOGOUT",
        resource_type="auth",
        resource_id=current_user.username,
        actor=current_user,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {"message": "Session successfully terminated."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.from_user(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    try:
        current_user.password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="AUTH_PASSWORD_CHANGED",
        resource_type="user",
        resource_id=current_user.username,
        actor=current_user,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated successfully."}
