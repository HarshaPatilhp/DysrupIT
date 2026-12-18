from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base_utils import utcnow


class ProcessingJob(Base):
    """Tracks forensic/intelligence processing runs with tool and version provenance."""

    __tablename__ = "processing_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_type: Mapped[str] = mapped_column(String(48), nullable=False)  # IMAGE_ELA, VIDEO_FRAMES, DOC_OCR, CORRELATION
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="Completed", nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    input_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    triggered_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceDerivedArtifact(Base):
    """Derived forensic outputs (ELA maps, video keyframes, thumbnails, OCR text) kept separate from originals."""

    __tablename__ = "evidence_derived_artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artifact_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    artifact_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # ELA_MAP, VIDEO_THUMBNAIL, VIDEO_KEYFRAME, OCR_TEXT
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), default="image/png", nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), default="", nullable=False)  # e.g. page=1 or t=4.20s
    perceptual_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExtractedEntity(Base):
    """Canonical & normalised candidate entity extracted from evidence or OSINT records."""

    __tablename__ = "extracted_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # DATE, LOCATION, ORGANISATION, IDENTIFIER, DOMAIN, IP, EMAIL, REFERENCE
    original_value: Mapped[str] = mapped_column(String(512), nullable=False)
    normalised_value: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    is_uncertain_date: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), default="Deterministic NLP/Regex", nullable=False)
    confidence_note: Mapped[str] = mapped_column(String(128), default="Candidate extraction", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    occurrences: Mapped[list["EntityOccurrence"]] = relationship(
        "EntityOccurrence", back_populates="entity", cascade="all, delete-orphan"
    )


class EntityOccurrence(Base):
    """Provenance link mapping an extracted entity back to an exact evidence item, page, frame, or OSINT source."""

    __tablename__ = "entity_occurrences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[int] = mapped_column(
        ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_record_type: Mapped[str] = mapped_column(String(32), nullable=False)  # EVIDENCE | OSINT_FINDING | SOURCE_SNAPSHOT
    source_record_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    source_record_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source_location: Mapped[str] = mapped_column(String(255), default="", nullable=False)  # page=1, frame=2, url=...
    snippet: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    entity: Mapped["ExtractedEntity"] = relationship("ExtractedEntity", back_populates="occurrences")


class CandidateRelationship(Base):
    """Explainable correlation lead between two records (evidence, OSINT finding, or entity)."""

    __tablename__ = "candidate_relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # EVIDENCE | OSINT_FINDING
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    source_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source_label: Mapped[str] = mapped_column(String(255), nullable=False)

    target_type: Mapped[str] = mapped_column(String(32), nullable=False)  # EVIDENCE | OSINT_FINDING
    target_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    target_code: Mapped[str] = mapped_column(String(32), nullable=False)
    target_label: Mapped[str] = mapped_column(String(255), nullable=False)

    relationship_type: Mapped[str] = mapped_column(String(48), nullable=False)  # SHARED_IDENTIFIER, TEXT_SIMILARITY, VISUAL_SIMILARITY, TEMPORAL_OVERLAP, MULTIMODAL_LEAD
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    scoring_methodology: Mapped[str] = mapped_column(String(255), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_info_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    contradictory_info_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    has_contradiction: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(48), default="Unresolved", nullable=False, index=True
    )  # Unresolved | Confirmed for investigative relevance | Rejected | Requires further examination
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    signals: Mapped[list["RelationshipSignal"]] = relationship(
        "RelationshipSignal", back_populates="candidate_relationship", cascade="all, delete-orphan"
    )
    reviews: Mapped[list["RelationshipReview"]] = relationship(
        "RelationshipReview", back_populates="candidate_relationship", cascade="all, delete-orphan"
    )


class RelationshipSignal(Base):
    """Individual explainable matching signal contributing to a CandidateRelationship."""

    __tablename__ = "relationship_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_relationships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False)  # IDENTIFIER | TEXT | VISUAL | TEMPORAL | ENTITY
    signal_name: Mapped[str] = mapped_column(String(128), nullable=False)
    signal_score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_detail: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    candidate_relationship: Mapped["CandidateRelationship"] = relationship("CandidateRelationship", back_populates="signals")


class RelationshipReview(Base):
    """Append-only human review decision history for candidate relationships."""

    __tablename__ = "relationship_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_relationships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(48), nullable=False)
    decision: Mapped[str] = mapped_column(String(48), nullable=False)
    remarks: Mapped[str] = mapped_column(Text, default="", nullable=False)
    contradiction_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    candidate_relationship: Mapped["CandidateRelationship"] = relationship("CandidateRelationship", back_populates="reviews")
    reviewer = relationship("User", foreign_keys=[reviewer_id], lazy="joined")


class SourceSnapshot(Base):
    """Preserved lawful public URL snapshot with duplicate content detection."""

    __tablename__ = "source_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), default="Public Web Page", nullable=False)
    retrieval_method: Mapped[str] = mapped_column(String(48), default="APPROVED_URL_FETCH", nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    text_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collection_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    source_limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="Processed", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="Pending Verification", nullable=False)
    is_duplicate_of_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    near_duplicate_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    storage_key: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    collected_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)


class EvaluationRun(Base):
    """Research evaluation benchmark run on synthetic ground-truth datasets."""

    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    total_duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    executed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    metrics: Mapped[list["EvaluationMetric"]] = relationship(
        "EvaluationMetric", back_populates="run", cascade="all, delete-orphan"
    )


class EvaluationMetric(Base):
    """Individual measured metric from an actual EvaluationRun."""

    __tablename__ = "evaluation_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(48), nullable=False)  # OSINT | FORENSICS | CORRELATION | WORKFLOW | HUMAN_REVIEW
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(24), default="ratio", nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    run: Mapped["EvaluationRun"] = relationship("EvaluationRun", back_populates="metrics")
