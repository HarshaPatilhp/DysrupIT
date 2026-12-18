from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


class ReportCreate(BaseModel):
    investigation_id: int
    title: str = Field(default="", max_length=255)
    format: Literal["PDF", "CSV"] = "PDF"
    include_unverified: bool = True


class ReportOut(BaseModel):
    id: int
    report_code: str
    investigation_id: int
    investigation_code: str
    investigation_title: str
    title: str
    format: str
    sha256_hash: str
    include_unverified: bool
    summary_snapshot: dict[str, Any] = Field(default_factory=dict)
    generated_by_name: str
    generated_at: datetime
