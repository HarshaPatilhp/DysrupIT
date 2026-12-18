from datetime import datetime
from typing import Any
from pydantic import BaseModel

from app.schemas.investigation import InvestigationListItem


class DashboardOverviewOut(BaseModel):
    total_investigations: int
    active_investigations: int
    escalated_investigations: int
    closed_investigations: int
    total_evidence: int
    verified_integrity_count: int
    integrity_rate_percent: float
    pending_forensic_exams: int
    total_osint_tasks: int
    total_osint_findings: int
    osint_pending_verification: int
    total_reports: int
    investigations_by_status: list[dict[str, Any]]
    investigations_by_priority: list[dict[str, Any]]
    evidence_by_category: list[dict[str, Any]]
    osint_by_verification: list[dict[str, Any]]
    recent_investigations: list[InvestigationListItem]
    recent_activity: list[dict[str, Any]]


class GlobalSearchHit(BaseModel):
    entity_type: str
    id: int
    code: str
    title: str
    subtitle: str
    link_path: str
    timestamp: datetime
