from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class OSINTSourceOut(BaseModel):
    id: int
    source_key: str
    name: str
    source_type: str
    description: str
    base_url: str
    requires_api_key: bool
    is_configured: bool
    is_enabled: bool
    is_live_provider: bool

    model_config = {"from_attributes": True}


class OSINTTaskCreate(BaseModel):
    investigation_id: int
    query: str = Field(..., min_length=2, max_length=512)
    source_keys: list[str] = Field(default_factory=lambda: ["live_public_web"])
    notes: str = Field(default="", max_length=2000)


class OSINTTaskOut(BaseModel):
    id: int
    task_code: str
    investigation_id: int
    investigation_code: str
    query: str
    selected_sources: list[str]
    status: str
    execution_mode: str
    result_count: int
    notes: str
    created_by_name: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class OSINTFindingManualCreate(BaseModel):
    investigation_id: int
    task_id: Optional[int] = None
    source_name: str = Field(..., min_length=2, max_length=128)
    source_url: str = Field(default="", max_length=1024)
    query_used: str = Field(default="", max_length=512)
    title: str = Field(..., min_length=3, max_length=255)
    retrieved_info: str = Field(..., min_length=5, max_length=10000)
    category: str = Field(default="Public Registry / Manual Entry", max_length=64)
    publication_timestamp: Optional[datetime] = None
    relevance_notes: str = Field(default="", max_length=2000)
    investigator_remarks: str = Field(default="", max_length=2000)


class OSINTFindingUpdate(BaseModel):
    relevance_status: Optional[Literal["Unreviewed", "Relevant", "Irrelevant"]] = None
    verification_status: Optional[Literal["Unverified", "Pending Verification", "Verified", "Disputed"]] = None
    relevance_notes: Optional[str] = Field(None, max_length=4000)
    investigator_remarks: Optional[str] = Field(None, max_length=4000)
    category: Optional[str] = Field(None, max_length=64)


class LinkedEvidenceBrief(BaseModel):
    link_id: int
    evidence_id: int
    evidence_code: str
    original_filename: str
    link_rationale: str


class OSINTFindingOut(BaseModel):
    id: int
    finding_code: str
    investigation_id: int
    investigation_code: str
    task_id: Optional[int] = None
    source_name: str
    source_url: str
    query_used: str
    origin_type: str  # DEMONSTRATION | MANUAL_ENTRY | LIVE_PUBLIC_API
    is_synthetic: bool
    title: str
    retrieved_info: str
    category: str
    collection_timestamp: datetime
    publication_timestamp: Optional[datetime] = None
    relevance_status: str
    verification_status: str
    relevance_notes: str
    investigator_remarks: str
    created_by_name: str
    reviewed_by_name: Optional[str] = None
    linked_evidence: list[LinkedEvidenceBrief] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class EvidenceLinkCreate(BaseModel):
    evidence_id: int
    link_rationale: str = Field(default="", max_length=1000)


class OSINTDashboardOut(BaseModel):
    total_tasks: int
    total_findings: int
    pending_verification: int
    verified_findings: int
    relevant_findings: int
    findings_by_source: list[dict[str, Any]]
    findings_by_origin: list[dict[str, Any]]
    recent_tasks: list[OSINTTaskOut]
