from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.auth import UserBrief


class EvidenceHashOut(BaseModel):
    id: int
    algorithm: str
    hash_value: str
    verification_status: str
    checked_by_name: Optional[str] = None
    checked_at: datetime
    notes: str


class CustodyEventOut(BaseModel):
    id: int
    event_code: str
    evidence_id: int
    evidence_code: str
    investigation_id: int
    investigation_code: str
    event_type: str
    actor_name: str
    actor_username: str
    from_user_name: Optional[str] = None
    to_user_name: Optional[str] = None
    sha256_snapshot: str
    integrity_status: str
    notes: str
    ip_address: Optional[str] = None
    created_at: datetime


class CustodyTransferCreate(BaseModel):
    to_user_id: int
    notes: str = Field(..., min_length=3, max_length=1000)


class EvidenceOut(BaseModel):
    id: int
    evidence_code: str
    investigation_id: int
    investigation_code: str
    investigation_title: str
    category: str
    description: str
    source_info: str
    collection_date: datetime
    upload_timestamp: datetime
    original_filename: str
    mime_type: str
    file_extension: str
    file_size_bytes: int
    sha256_hash: str
    file_metadata_json: dict[str, Any] = Field(default_factory=dict)
    submitted_by: UserBrief
    current_custodian: UserBrief
    examination_status: str
    integrity_status: str
    last_verified_at: Optional[datetime] = None
    remarks: str
    is_synthetic: bool
    created_at: datetime


class EvidenceDetailOut(EvidenceOut):
    hash_history: list[EvidenceHashOut] = Field(default_factory=list)
    custody_events: list[CustodyEventOut] = Field(default_factory=list)


class IntegrityVerifyResponse(BaseModel):
    evidence_id: int
    evidence_code: str
    expected_sha256: str
    actual_sha256: Optional[str] = None
    verification_status: str  # MATCH | MISMATCH | MISSING
    integrity_status: str
    checked_at: datetime
    notes: str


class ForensicFindingCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    category: str = Field(default="Metadata Artifact", max_length=64)
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = "INFO"
    origin_kind: Literal["AUTOMATED_EXTRACTION", "INVESTIGATOR_OBSERVATION"] = "INVESTIGATOR_OBSERVATION"
    verification_status: Literal["Unverified", "Verified", "Disputed"] = "Unverified"
    description: str = Field(..., min_length=3, max_length=5000)
    details_json: dict[str, Any] = Field(default_factory=dict)


class ForensicFindingUpdate(BaseModel):
    verification_status: Optional[Literal["Unverified", "Verified", "Disputed"]] = None
    severity: Optional[Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]] = None
    description: Optional[str] = Field(None, min_length=3, max_length=5000)


class ForensicFindingOut(BaseModel):
    id: int
    finding_code: str
    examination_id: int
    evidence_id: int
    investigation_id: int
    title: str
    category: str
    severity: str
    origin_kind: str
    verification_status: str
    description: str
    details_json: dict[str, Any] = Field(default_factory=dict)
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class ExaminationCreateOrUpdate(BaseModel):
    status: Literal["In Progress", "Completed", "Reviewed"] = "Completed"
    examiner_observations: str = Field(default="", max_length=8000)
    methodology: str = Field(
        default="Safe static format parsing, metadata inspection, and SHA-256 verification",
        max_length=2000,
    )
    summary: str = Field(default="", max_length=5000)
    examination_status_for_evidence: Optional[
        Literal["Pending", "In Progress", "Examined", "Verified", "Flagged"]
    ] = None


class ForensicExaminationOut(BaseModel):
    id: int
    exam_code: str
    evidence_id: int
    evidence_code: str
    original_filename: str
    investigation_id: int
    investigation_code: str
    examiner: UserBrief
    status: str
    integrity_verified: bool
    extracted_metadata: dict[str, Any] = Field(default_factory=dict)
    automated_indicators: dict[str, Any] = Field(default_factory=dict)
    examiner_observations: str
    methodology: str
    summary: str
    findings: list[ForensicFindingOut] = Field(default_factory=list)
    started_at: datetime
    completed_at: Optional[datetime] = None
    updated_at: datetime


class ForensicDashboardOut(BaseModel):
    total_evidence: int
    pending_examinations: int
    verified_integrity_count: int
    mismatch_or_missing_count: int
    active_investigation_evidence_count: int
    by_category: list[dict[str, Any]]
    by_examination_status: list[dict[str, Any]]
    recent_custody_events: list[CustodyEventOut]
