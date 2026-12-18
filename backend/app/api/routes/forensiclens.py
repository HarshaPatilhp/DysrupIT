from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, record_audit_log
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_INVESTIGATOR,
    ensure_investigation_access,
)
from app.core.storage import get_storage_backend
from app.database import get_db
from app.models.auth import User
from app.models.forensic import Evidence
from app.models.intelligence import EvidenceDerivedArtifact, ProcessingJob
from app.services.forensiclens_service import (
    analyze_document_evidence,
    analyze_image_evidence,
    analyze_video_evidence,
)

router = APIRouter(prefix="/api/forensics", tags=["ForensicLens"])


def _serialize_artifact(a: EvidenceDerivedArtifact) -> dict:
    return {
        "id": a.id,
        "artifact_code": a.artifact_code,
        "evidence_id": a.evidence_id,
        "investigation_id": a.investigation_id,
        "job_id": a.job_id,
        "artifact_type": a.artifact_type,
        "mime_type": a.mime_type,
        "sha256_hash": a.sha256_hash,
        "source_reference": a.source_reference,
        "perceptual_hash": a.perceptual_hash,
        "metadata_json": a.metadata_json,
        "created_at": a.created_at.isoformat(),
    }


def _serialize_job(j: ProcessingJob) -> dict:
    return {
        "id": j.id,
        "job_code": j.job_code,
        "investigation_id": j.investigation_id,
        "evidence_id": j.evidence_id,
        "job_type": j.job_type,
        "tool_name": j.tool_name,
        "tool_version": j.tool_version,
        "status": j.status,
        "duration_ms": j.duration_ms,
        "input_sha256": j.input_sha256,
        "summary_json": j.summary_json,
        "error_message": j.error_message,
        "created_at": j.created_at.isoformat(),
    }


@router.post("/images/{evidence_id}/analyze")
def run_image_analysis(
    evidence_id: int,
    request: Request,
    ela_quality: int = Query(90, ge=50, le=98),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    try:
        res = analyze_image_evidence(db, evidence=ev, actor=current_user, ela_quality=ela_quality)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="FORENSICLENS_IMAGE_ANALYZED",
        resource_type="evidence",
        resource_id=ev.evidence_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={"job_code": res["job"].job_code, "ela_artifact": res["ela_artifact"].artifact_code},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {
        "evidence_code": ev.evidence_code,
        "job": _serialize_job(res["job"]),
        "ela_artifact": _serialize_artifact(res["ela_artifact"]),
        "perceptual_hashes": res["perceptual_hashes"],
        "compression_indicators": res["compression_indicators"],
        "ela_stats": res["ela_stats"],
        "exact_duplicates": res["exact_duplicates"],
        "visually_similar": res["visually_similar"],
    }


@router.post("/videos/{evidence_id}/analyze")
def run_video_analysis(
    evidence_id: int,
    request: Request,
    max_keyframes: int = Query(6, ge=1, le=20),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    try:
        res = analyze_video_evidence(db, evidence=ev, actor=current_user, max_keyframes=max_keyframes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="FORENSICLENS_VIDEO_ANALYZED",
        resource_type="evidence",
        resource_id=ev.evidence_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={"job_code": res["job"].job_code, "keyframes": len(res["keyframe_artifacts"])},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {
        "evidence_code": ev.evidence_code,
        "job": _serialize_job(res["job"]),
        "video_metadata": res["video_metadata"],
        "temporal_consistency": res["temporal_consistency"],
        "duplicate_frames": res["duplicate_frames"],
        "thumbnail_artifact": _serialize_artifact(res["thumbnail_artifact"]) if res["thumbnail_artifact"] else None,
        "keyframe_artifacts": [_serialize_artifact(a) for a in res["keyframe_artifacts"]],
    }


@router.post("/documents/{evidence_id}/analyze")
def run_document_analysis(
    evidence_id: int,
    request: Request,
    run_ocr: bool = Query(True),
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=True)

    res = analyze_document_evidence(db, evidence=ev, actor=current_user, run_ocr=run_ocr)
    record_audit_log(
        db,
        action="FORENSICLENS_DOCUMENT_ANALYZED",
        resource_type="evidence",
        resource_id=ev.evidence_code,
        actor=current_user,
        investigation_id=ev.investigation_id,
        details={"job_code": res["job"].job_code, "segments": len(res["segments"])},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return {
        "evidence_code": ev.evidence_code,
        "job": _serialize_job(res["job"]),
        "text_artifact": _serialize_artifact(res["text_artifact"]) if res["text_artifact"] else None,
        "segments": res["segments"],
        "ocr_details": res["ocr_details"],
        "duplicates": res["duplicates"],
    }


@router.get("/evidence/{evidence_id}/provenance")
def get_evidence_provenance(
    evidence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    ensure_investigation_access(db, current_user, ev.investigation_id, require_write=False)

    jobs = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.evidence_id == ev.id)
        .order_by(desc(ProcessingJob.created_at))
    ).all()
    artifacts = db.scalars(
        select(EvidenceDerivedArtifact)
        .where(EvidenceDerivedArtifact.evidence_id == ev.id)
        .order_by(desc(EvidenceDerivedArtifact.created_at))
    ).all()
    return {
        "evidence_code": ev.evidence_code,
        "original_filename": ev.original_filename,
        "original_sha256": ev.sha256_hash,
        "storage_separation": {
            "original_location": f"evidence_originals/{ev.storage_key}",
            "derived_count": len(artifacts),
        },
        "processing_jobs": [_serialize_job(j) for j in jobs],
        "derived_artifacts": [_serialize_artifact(a) for a in artifacts],
    }


@router.get("/artifacts/{artifact_id}/download")
def download_derived_artifact(
    artifact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = db.get(EvidenceDerivedArtifact, artifact_id)
    if not art:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Derived artifact not found.")
    ensure_investigation_access(db, current_user, art.investigation_id, require_write=False)

    storage = get_storage_backend()
    try:
        content = storage.read_derived(art.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Derived file missing from storage.") from exc

    return Response(
        content=content,
        media_type=art.mime_type,
        headers={"X-Artifact-SHA256": art.sha256_hash},
    )
