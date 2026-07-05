from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.dlq import DLQOut
from backend.schemas.job import JobOut
from backend.services.dlq import DLQService
from backend.routers.auth import get_current_user

router = APIRouter(tags=["Dead Letter Queue"])

@router.get("/projects/{proj_id}/dlq", response_model=List[DLQOut])
def get_project_dlq(
    proj_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all jobs in the Dead Letter Queue (DLQ) for this project."""
    return DLQService.list_dlq(db, proj_id, current_user.id)

@router.post("/dlq/{dlq_id}/retry", response_model=JobOut)
def retry_dlq_job(
    dlq_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Re-enqueue a failed job from the Dead Letter Queue for processing."""
    return DLQService.retry_dlq_job(db, dlq_id, current_user.id)

@router.delete("/dlq/{dlq_id}", status_code=status.HTTP_200_OK)
def delete_dlq_job(
    dlq_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Permanently delete a record from the Dead Letter Queue."""
    return DLQService.delete_dlq_job(db, dlq_id, current_user.id)
