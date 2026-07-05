from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.project import ProjectCreate, ProjectOut
from backend.services.project import ProjectService
from backend.routers.auth import get_current_user

# Note: We structure the router prefix at /projects but also provide nested routes
router = APIRouter(tags=["Projects"])

@router.post("/organizations/{org_id}/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    org_id: UUID,
    schema: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new project within the specified organization."""
    return ProjectService.create_project(db, org_id, schema, current_user.id)

@router.get("/organizations/{org_id}/projects", response_model=List[ProjectOut])
def list_projects(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all projects associated with the organization."""
    return ProjectService.list_projects(db, org_id, current_user.id)

@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve detailed properties of a single project."""
    return ProjectService.get_project(db, project_id, current_user.id)
