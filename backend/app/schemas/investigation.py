from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.auth import UserBrief

InvestigationStatusType = Literal[
    "New",
    "Active",
    "Under Review",
    "Pending Verification",
    "Escalated",
    "Closed",
]
InvestigationPriorityType = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class InvestigationCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=5000)
    category: str = Field(default="Cyber & Digital Incident", max_length=64)
    priority: InvestigationPriorityType = "MEDIUM"
    status: InvestigationStatusType = "New"
    lead_investigator_id: Optional[int] = None
    summary: str = Field(default="", max_length=5000)
    is_synthetic: bool = False


class InvestigationUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=5, max_length=5000)
    category: Optional[str] = Field(None, max_length=64)
    priority: Optional[InvestigationPriorityType] = None
    status: Optional[InvestigationStatusType] = None
    progress_percent: Optional[int] = Field(None, ge=0, le=100)
    lead_investigator_id: Optional[int] = None
    summary: Optional[str] = Field(None, max_length=8000)
    conclusion: Optional[str] = Field(None, max_length=8000)


class AssignmentCreate(BaseModel):
    user_id: int
    assignment_role: str = Field(default="Investigator", max_length=32)


class AssignmentOut(BaseModel):
    id: int
    investigation_id: int
    user: UserBrief
    assignment_role: str
    assigned_by_name: Optional[str] = None
    assigned_at: datetime


class InvestigationNoteCreate(BaseModel):
    note_type: Literal["GENERAL", "ANALYTICAL", "CONCLUSION", "VERIFICATION"] = "GENERAL"
    content: str = Field(..., min_length=2, max_length=5000)
    is_verified_fact: bool = False


class InvestigationNoteOut(BaseModel):
    id: int
    investigation_id: int
    note_type: str
    content: str
    is_verified_fact: bool
    author: UserBrief
    created_at: datetime
    updated_at: datetime


class InvestigationListItem(BaseModel):
    id: int
    investigation_code: str
    title: str
    description: str
    category: str
    priority: str
    status: str
    progress_percent: int
    lead_investigator: Optional[UserBrief] = None
    evidence_count: int = 0
    osint_finding_count: int = 0
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class TimelineEventOut(BaseModel):
    timestamp: datetime
    domain: str  # INVESTIGATION | FORENSIC | CUSTODY | OSINT | REPORT | NOTE
    event_type: str
    title: str
    description: str
    actor_name: str
    reference_code: Optional[str] = None
    epistemic_label: Optional[str] = None


class InvestigationDetailOut(BaseModel):
    id: int
    investigation_code: str
    title: str
    description: str
    category: str
    priority: str
    status: str
    progress_percent: int
    summary: str
    conclusion: str
    is_synthetic: bool
    created_by: UserBrief
    lead_investigator: Optional[UserBrief] = None
    assignments: list[AssignmentOut] = Field(default_factory=list)
    notes: list[InvestigationNoteOut] = Field(default_factory=list)
    evidence_count: int = 0
    osint_task_count: int = 0
    osint_finding_count: int = 0
    report_count: int = 0
    created_at: datetime
    updated_at: datetime
    closed_at: Optional[datetime] = None
