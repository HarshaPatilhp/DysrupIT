from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base_utils import utcnow


class OSINTSource(Base):
    __tablename__ = "osint_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    requires_api_key: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_configured: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_live_provider: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OSINTTask(Base):
    __tablename__ = "osint_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    query: Mapped[str] = mapped_column(String(512), nullable=False)
    selected_sources: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Completed", nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), default="DEMONSTRATION", nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    investigation = relationship("Investigation", lazy="joined")
    created_by = relationship("User", foreign_keys=[created_by_id], lazy="joined")
    findings: Mapped[list["OSINTFinding"]] = relationship("OSINTFinding", back_populates="task")


class OSINTFinding(Base):
    __tablename__ = "osint_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("osint_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("osint_sources.id", ondelete="SET NULL"), nullable=True
    )
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    query_used: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    origin_type: Mapped[str] = mapped_column(
        String(32), default="DEMONSTRATION", nullable=False, index=True
    )  # LIVE_PUBLIC_API | MANUAL_ENTRY | DEMONSTRATION
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    retrieved_info: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Domain / Infrastructure", nullable=False)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    publication_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    relevance_status: Mapped[str] = mapped_column(String(24), default="Unreviewed", nullable=False, index=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="Pending Verification", nullable=False, index=True
    )
    relevance_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    investigator_remarks: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reviewed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    investigation = relationship("Investigation", lazy="joined")
    task: Mapped[Optional["OSINTTask"]] = relationship("OSINTTask", back_populates="findings")
    source: Mapped[Optional["OSINTSource"]] = relationship("OSINTSource", lazy="joined")
    created_by = relationship("User", foreign_keys=[created_by_id], lazy="joined")
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id], lazy="joined")
    evidence_links: Mapped[list["EvidenceOSINTLink"]] = relationship(
        "EvidenceOSINTLink", back_populates="osint_finding", cascade="all, delete-orphan"
    )


class EvidenceOSINTLink(Base):
    __tablename__ = "evidence_osint_links"
    __table_args__ = (UniqueConstraint("evidence_id", "osint_finding_id", name="uq_evidence_osint_link"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    osint_finding_id: Mapped[int] = mapped_column(
        ForeignKey("osint_findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    link_rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    linked_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = relationship("Evidence", lazy="joined")
    osint_finding: Mapped["OSINTFinding"] = relationship("OSINTFinding", back_populates="evidence_links")
    linked_by = relationship("User", foreign_keys=[linked_by_id], lazy="joined")
