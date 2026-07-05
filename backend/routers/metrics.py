from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.services.metrics import MetricsService
from backend.routers.auth import get_current_user

router = APIRouter(tags=["Metrics & Analytics"])

@router.get("/projects/{proj_id}/metrics")
def get_project_dashboard_metrics(
    proj_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve combined telemetry metrics for the project dashboard."""
    return MetricsService.get_dashboard_metrics(db, proj_id, current_user.id)
