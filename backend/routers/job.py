from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.job import JobCreate, JobOut, CronJobCreate, CronJobOut, JobDetailsOut
from backend.services.job import JobService
from backend.routers.auth import get_current_user

router = APIRouter(tags=["Jobs"])

@router.post("/projects/{proj_id}/jobs", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def enqueue_job(
    proj_id: UUID,
    schema: JobCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Enqueue an asynchronous background job under the specified project."""
    return JobService.create_job(db, proj_id, schema, current_user.id)

@router.post("/projects/{proj_id}/cron-jobs", response_model=CronJobOut, status_code=status.HTTP_201_CREATED)
def create_cron_job(
    proj_id: UUID,
    schema: CronJobCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new recurring cron job schedule under the project."""
    return JobService.create_cron_job(db, proj_id, schema, current_user.id)

@router.get("/projects/{proj_id}/jobs", response_model=List[JobOut])
def list_jobs(
    proj_id: UUID,
    status: Optional[str] = Query(None, description="Filter jobs by status (queued, running, completed, failed, dlq)"),
    search: Optional[str] = Query(None, description="Search jobs by name"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Filter, search, and paginate historical and scheduled jobs for a project."""
    return JobService.list_jobs(db, proj_id, status, search, limit, offset, current_user.id)

@router.get("/jobs/{job_id}", response_model=JobDetailsOut)
def get_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetch complete execution history, log lines, and configurations for a single job."""
    return JobService.get_job_details(db, job_id, current_user.id)

@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Cancel a queued or scheduled job. Running jobs cannot be cancelled this way."""
    return JobService.cancel_job(db, job_id, current_user.id)
