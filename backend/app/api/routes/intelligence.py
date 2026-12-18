from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, record_audit_log
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
    get_accessible_investigation_ids,
)
from app.database import get_db
from app.models.auth import User
from app.models.intelligence import (
    CandidateRelationship,
    ExtractedEntity,
    RelationshipReview,
)
from app.services.intelligence_service import (
    build_intelligence_timeline,
    build_investigation_graph,
    run_entity_extraction_for_investigation,
    run_multimodal_correlation,
)

router = APIRouter(prefix="/api/intelligence", tags=["TOI Intelligence & Graph"])


class ReviewDecisionCreate(BaseModel):
    decision: Literal[
        "Confirmed for investigative relevance",
        "Rejected",
        "Unresolved",
        "Requires further examination",
    ]
    remarks: str = Field(default="", max_length=3000)
    contradiction_reviewed: bool = False


def _serialize_entity(e: ExtractedEntity) -> dict:
    return {
        "id": e.id,
        "entity_code": e.entity_code,
        "investigation_id": e.investigation_id,
        "entity_type": e.entity_type,
        "original_value": e.original_value,
        "normalised_value": e.normalised_value,
        "is_uncertain_date": e.is_uncertain_date,
        "extraction_method": e.extraction_method,
        "confidence_note": e.confidence_note,
        "occurrences": [
            {
                "id": o.id,
                "source_record_type": o.source_record_type,
                "source_record_id": o.source_record_id,
                "source_record_code": o.source_record_code,
                "source_location": o.source_location,
                "snippet": o.snippet,
            }
            for o in e.occurrences
        ],
        "created_at": e.created_at.isoformat(),
    }


def _serialize_relationship(r: CandidateRelationship) -> dict:
    return {
        "id": r.id,
        "relationship_code": r.relationship_code,
        "investigation_id": r.investigation_id,
        "source_type": r.source_type,
        "source_id": r.source_id,
        "source_code": r.source_code,
        "source_label": r.source_label,
        "target_type": r.target_type,
        "target_id": r.target_id,
        "target_code": r.target_code,
        "target_label": r.target_label,
        "relationship_type": r.relationship_type,
        "similarity_score": r.similarity_score,
        "scoring_methodology": r.scoring_methodology,
        "explanation": r.explanation,
        "supporting_info": r.supporting_info_json,
        "contradictory_info": r.contradictory_info_json,
        "has_contradiction": r.has_contradiction,
        "review_status": r.review_status,
        "signals": [
            {
                "id": s.id,
                "signal_type": s.signal_type,
                "signal_name": s.signal_name,
                "signal_score": s.signal_score,
                "evidence_detail": s.evidence_detail,
                "source_reference": s.source_reference,
            }
            for s in r.signals
        ],
        "reviews": [
            {
                "id": rev.id,
                "reviewer_id": rev.reviewer_id,
                "reviewer_name": rev.reviewer.full_name if rev.reviewer else "System",
                "previous_status": rev.previous_status,
                "decision": rev.decision,
                "remarks": rev.remarks,
                "contradiction_reviewed": rev.contradiction_reviewed,
                "created_at": rev.created_at.isoformat(),
            }
            for rev in r.reviews
        ],
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.post("/entities/extract/{investigation_id}")
def extract_entities(
    investigation_id: int,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    res = run_entity_extraction_for_investigation(db, investigation_id=inv.id)
    record_audit_log(
        db,
        action="TOI_ENTITIES_EXTRACTED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"entities_count": res["entities_count"]},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {
        "investigation_code": inv.investigation_code,
        "entities_count": res["entities_count"],
        "entities": [_serialize_entity(e) for e in res["entities"]],
    }


@router.get("/entities")
def list_entities(
    investigation_id: int = Query(...),
    entity_type: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    stmt = select(ExtractedEntity).where(ExtractedEntity.investigation_id == investigation_id)
    if entity_type:
        stmt = stmt.where(ExtractedEntity.entity_type == entity_type)
    rows = db.scalars(stmt.order_by(ExtractedEntity.entity_type.asc())).all()
    return [_serialize_entity(e) for e in rows]


@router.post("/matching/{investigation_id}")
def run_matching_engine(
    investigation_id: int,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=True)
    rels = run_multimodal_correlation(db, investigation_id=inv.id)
    record_audit_log(
        db,
        action="TOI_CORRELATION_EXECUTED",
        resource_type="investigation",
        resource_id=inv.investigation_code,
        actor=current_user,
        investigation_id=inv.id,
        details={"candidate_relationships_generated": len(rels)},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    all_rels = db.scalars(
        select(CandidateRelationship)
        .where(CandidateRelationship.investigation_id == inv.id)
        .order_by(desc(CandidateRelationship.similarity_score))
    ).all()
    return {
        "investigation_code": inv.investigation_code,
        "generated_count": len(rels),
        "relationships": [_serialize_relationship(r) for r in all_rels],
    }


@router.get("/relationships")
def list_relationships(
    investigation_id: Optional[int] = Query(None),
    review_status: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CandidateRelationship).order_by(desc(CandidateRelationship.similarity_score))
    accessible = get_accessible_investigation_ids(db, current_user)
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(CandidateRelationship.investigation_id.in_(accessible))
    if investigation_id is not None:
        stmt = stmt.where(CandidateRelationship.investigation_id == investigation_id)
    if review_status:
        stmt = stmt.where(CandidateRelationship.review_status == review_status)
    rows = db.scalars(stmt).all()
    return [_serialize_relationship(r) for r in rows]


@router.get("/relationships/{rel_id}")
def get_relationship_detail(
    rel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rel = db.get(CandidateRelationship, rel_id)
    if not rel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate relationship not found.")
    ensure_investigation_access(db, current_user, rel.investigation_id, require_write=False)
    return _serialize_relationship(rel)


@router.get("/graph/{investigation_id}")
def get_relationship_graph(
    investigation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    return build_investigation_graph(db, inv)


@router.get("/timeline/{investigation_id}")
def get_intelligence_timeline(
    investigation_id: int,
    category: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    events = build_intelligence_timeline(db, inv)
    if category:
        events = [e for e in events if e["category"] == category]
    return events


@router.post("/reviews/{rel_id}")
def review_candidate_relationship(
    rel_id: int,
    payload: ReviewDecisionCreate,
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    rel = db.get(CandidateRelationship, rel_id)
    if not rel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate relationship not found.")
    ensure_investigation_access(db, current_user, rel.investigation_id, require_write=True)

    prev = rel.review_status
    rel.review_status = payload.decision

    rev = RelationshipReview(
        relationship_id=rel.id,
        investigation_id=rel.investigation_id,
        reviewer_id=current_user.id,
        previous_status=prev,
        decision=payload.decision,
        remarks=payload.remarks.strip(),
        contradiction_reviewed=payload.contradiction_reviewed,
    )
    db.add(rev)
    db.flush()

    record_audit_log(
        db,
        action="RELATIONSHIP_REVIEWED",
        resource_type="candidate_relationship",
        resource_id=rel.relationship_code,
        actor=current_user,
        investigation_id=rel.investigation_id,
        details={
            "previous_status": prev,
            "decision": payload.decision,
            "contradiction_reviewed": payload.contradiction_reviewed,
        },
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(rel)
    return _serialize_relationship(rel)


@router.get("/reviews")
def list_reviews(
    investigation_id: int = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_investigation_access(db, current_user, investigation_id, require_write=False)
    rows = db.scalars(
        select(RelationshipReview)
        .where(RelationshipReview.investigation_id == investigation_id)
        .order_by(desc(RelationshipReview.created_at))
    ).all()
    return [
        {
            "id": rev.id,
            "relationship_id": rev.relationship_id,
            "reviewer_name": rev.reviewer.full_name if rev.reviewer else "System",
            "previous_status": rev.previous_status,
            "decision": rev.decision,
            "remarks": rev.remarks,
            "contradiction_reviewed": rev.contradiction_reviewed,
            "created_at": rev.created_at.isoformat(),
        }
        for rev in rows
    ]
