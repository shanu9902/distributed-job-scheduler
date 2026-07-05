from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.queue import QueueCreate, QueueUpdate, QueueOut, RetryPolicyCreate, RetryPolicyOut
from backend.services.queue import QueueService
from backend.routers.auth import get_current_user

router = APIRouter(tags=["Queues & Policies"])

@router.post("/projects/{proj_id}/queues", response_model=QueueOut, status_code=status.HTTP_201_CREATED)
def create_queue(
    proj_id: UUID,
    schema: QueueCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new job queue inside the specified project."""
    return QueueService.create_queue(db, proj_id, schema, current_user.id)

@router.get("/projects/{proj_id}/queues", response_model=List[QueueOut])
def list_queues(
    proj_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all job queues configured under the specified project."""
    return QueueService.list_project_queues(db, proj_id, current_user.id)

@router.put("/queues/{queue_id}", response_model=QueueOut)
def update_queue(
    queue_id: UUID,
    schema: QueueUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update queue properties (concurrency, priority, retry policy)."""
    return QueueService.update_queue(db, queue_id, schema, current_user.id)

@router.post("/queues/{queue_id}/pause", response_model=QueueOut)
def pause_queue(
    queue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Pause execution of jobs in this queue. Workers will skip this queue when polling."""
    schema = QueueUpdate(is_paused=True)
    return QueueService.update_queue(db, queue_id, schema, current_user.id)

@router.post("/queues/{queue_id}/resume", response_model=QueueOut)
def resume_queue(
    queue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Resume execution of jobs in this queue. Workers will resume polling from it."""
    schema = QueueUpdate(is_paused=False)
    return QueueService.update_queue(db, queue_id, schema, current_user.id)

@router.get("/queues/{queue_id}/metrics")
def get_queue_metrics(
    queue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve runtime job metrics for the queue (queue depth, running, DLQ size)."""
    return QueueService.get_queue_metrics(db, queue_id, current_user.id)

# Retry Policies Routes
@router.post("/projects/{proj_id}/retry-policies", response_model=RetryPolicyOut, status_code=status.HTTP_201_CREATED)
def create_retry_policy(
    proj_id: UUID,
    schema: RetryPolicyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Define a new retry policy (linear/fixed/exponential) under a project."""
    return QueueService.create_retry_policy(db, proj_id, schema, current_user.id)

@router.get("/projects/{proj_id}/retry-policies", response_model=List[RetryPolicyOut])
def list_retry_policies(
    proj_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all retry policies defined in a project."""
    return QueueService.list_retry_policies(db, proj_id, current_user.id)
