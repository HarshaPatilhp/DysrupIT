from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.audit import extract_client_ip, record_audit_log
from app.core.rbac import ROLE_ADMIN, ROLE_ANALYST, ROLE_INVESTIGATOR
from app.database import get_db
from app.models.auth import User
from app.models.intelligence import EvaluationRun
from app.services.evaluation_service import run_synthetic_evaluation_suite

router = APIRouter(prefix="/api/evaluation", tags=["Research Evaluation"])


def _serialize_run(run: EvaluationRun) -> dict:
    return {
        "id": run.id,
        "run_code": run.run_code,
        "dataset_name": run.dataset_name,
        "description": run.description,
        "total_duration_ms": run.total_duration_ms,
        "created_at": run.created_at.isoformat(),
        "metrics": [
            {
                "id": m.id,
                "domain": m.domain,
                "metric_name": m.metric_name,
                "metric_value": m.metric_value,
                "unit": m.unit,
                "details_json": m.details_json,
            }
            for m in run.metrics
        ],
    }


@router.post("/run", status_code=status.HTTP_201_CREATED)
def execute_evaluation(
    request: Request,
    current_user: User = Depends(require_roles([ROLE_ADMIN, ROLE_INVESTIGATOR, ROLE_ANALYST])),
    db: Session = Depends(get_db),
):
    run = run_synthetic_evaluation_suite(db, actor=current_user)
    record_audit_log(
        db,
        action="RESEARCH_EVALUATION_EXECUTED",
        resource_type="evaluation_run",
        resource_id=run.run_code,
        actor=current_user,
        details={"duration_ms": run.total_duration_ms, "metrics_count": len(run.metrics)},
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.get("/runs")
def list_evaluation_runs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(20)).all()
    return [_serialize_run(r) for r in rows]
