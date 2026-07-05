from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.batch import BatchCreate, BatchOut, BatchDetailsOut
from backend.services.batch import BatchService
from backend.routers.auth import get_current_user

router = APIRouter(tags=["Batches"])

@router.post("/projects/{proj_id}/batches", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def enqueue_batch(
    proj_id: UUID,
    schema: BatchCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Enqueue a batch of multiple jobs transactionally under the specified project."""
    return BatchService.create_batch(db, proj_id, schema, current_user.id)

@router.get("/projects/{proj_id}/batches", response_model=List[BatchOut])
def list_batches(
    proj_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List historical and active batches in a project."""
    return BatchService.list_batches(db, proj_id, current_user.id)

@router.get("/batches/{batch_id}", response_model=BatchDetailsOut)
def get_batch(
    batch_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve detailed statistics and constituent job models for a single batch."""
    return BatchService.get_batch_details(db, batch_id, current_user.id)

@router.post("/batches/{batch_id}/cancel", response_model=BatchOut)
def cancel_batch(
    batch_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Cancel all pending or scheduled jobs inside a batch."""
    return BatchService.cancel_batch(db, batch_id, current_user.id)
