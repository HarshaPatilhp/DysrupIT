from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class RoleOut(BaseModel):
    id: int
    name: str
    description: str
    permissions_json: dict[str, Any] = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class UserBrief(BaseModel):
    id: int
    username: str
    full_name: str
    email: str
    role_name: str
    department: str

    @classmethod
    def from_user(cls, user) -> "UserBrief":
        return cls(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            email=user.email,
            role_name=user.role.name if user.role else "VIEWER",
            department=user.department,
        )


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    department: str
    role_id: int
    role_name: str
    is_active: bool
    is_synthetic: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime

    @classmethod
    def from_user(cls, user) -> "UserOut":
        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            department=user.department,
            role_id=user.role_id,
            role_name=user.role.name if user.role else "VIEWER",
            is_active=user.is_active,
            is_synthetic=user.is_synthetic,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: int
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=128)
    password: str = Field(..., min_length=8, max_length=128)
    role_name: Literal["ADMIN", "INVESTIGATOR", "ANALYST", "VIEWER"] = "INVESTIGATOR"
    department: str = Field(default="Digital Investigations", max_length=128)


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=128)
    email: Optional[EmailStr] = None
    department: Optional[str] = Field(None, max_length=128)
    role_name: Optional[Literal["ADMIN", "INVESTIGATOR", "ANALYST", "VIEWER"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=4, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class SystemSettingOut(BaseModel):
    id: int
    setting_key: str
    setting_value: str
    value_type: str
    description: str
    is_sensitive: bool
    updated_at: datetime

    model_config = {"from_attributes": True}


class SystemSettingUpdate(BaseModel):
    setting_value: str = Field(..., max_length=2000)


class AuditLogOut(BaseModel):
    id: int
    actor_id: Optional[int] = None
    actor_username: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    investigation_id: Optional[int] = None
    status: str
    details_json: dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationOut(BaseModel):
    id: int
    title: str
    message: str
    severity: str
    link_path: Optional[str] = None
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}
