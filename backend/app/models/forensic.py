from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base_utils import utcnow


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_info: Mapped[str] = mapped_column(String(255), nullable=False)
    collection_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    upload_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    submitted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    current_custodian_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    examination_status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False, index=True)
    integrity_status: Mapped[str] = mapped_column(String(32), default="Verified", nullable=False, index=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    remarks: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    investigation = relationship("Investigation", lazy="joined")
    submitted_by = relationship("User", foreign_keys=[submitted_by_id], lazy="joined")
    current_custodian = relationship("User", foreign_keys=[current_custodian_id], lazy="joined")
    hashes: Mapped[list["EvidenceHash"]] = relationship(
        "EvidenceHash", back_populates="evidence", cascade="all, delete-orphan"
    )
    custody_events: Mapped[list["ChainOfCustodyEvent"]] = relationship(
        "ChainOfCustodyEvent", back_populates="evidence", cascade="all, delete-orphan"
    )
    examinations: Mapped[list["ForensicExamination"]] = relationship(
        "ForensicExamination", back_populates="evidence", cascade="all, delete-orphan"
    )


class EvidenceHash(Base):
    __tablename__ = "evidence_hashes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    algorithm: Mapped[str] = mapped_column(String(16), default="SHA-256", nullable=False)
    hash_value: Mapped[str] = mapped_column(String(128), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False)  # BASELINE, MATCH, MISMATCH, MISSING
    checked_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    evidence: Mapped["Evidence"] = relationship("Evidence", back_populates="hashes")
    checked_by = relationship("User", foreign_keys=[checked_by_id], lazy="joined")


class ChainOfCustodyEvent(Base):
    """Append-only custody ledger for every evidence interaction."""

    __tablename__ = "chain_of_custody_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    from_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    to_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sha256_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    integrity_status: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    evidence: Mapped["Evidence"] = relationship("Evidence", back_populates="custody_events")
    actor = relationship("User", foreign_keys=[actor_id], lazy="joined")
    from_user = relationship("User", foreign_keys=[from_user_id], lazy="joined")
    to_user = relationship("User", foreign_keys=[to_user_id], lazy="joined")


class ForensicExamination(Base):
    __tablename__ = "forensic_examinations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exam_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    examiner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="In Progress", nullable=False)
    integrity_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    automated_indicators: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    examiner_observations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    methodology: Mapped[str] = mapped_column(Text, default="Safe static format parsing and SHA-256 verification", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    evidence: Mapped["Evidence"] = relationship("Evidence", back_populates="examinations")
    examiner = relationship("User", foreign_keys=[examiner_id], lazy="joined")
    findings: Mapped[list["ForensicFinding"]] = relationship(
        "ForensicFinding", back_populates="examination", cascade="all, delete-orphan"
    )


class ForensicFinding(Base):
    __tablename__ = "forensic_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    examination_id: Mapped[int] = mapped_column(
        ForeignKey("forensic_examinations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Metadata Artifact", nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="INFO", nullable=False)
    origin_kind: Mapped[str] = mapped_column(
        String(32), default="INVESTIGATOR_OBSERVATION", nullable=False
    )  # AUTOMATED_EXTRACTION | INVESTIGATOR_OBSERVATION
    verification_status: Mapped[str] = mapped_column(String(32), default="Unverified", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    examination: Mapped["ForensicExamination"] = relationship("ForensicExamination", back_populates="findings")
    created_by = relationship("User", foreign_keys=[created_by_id], lazy="joined")
