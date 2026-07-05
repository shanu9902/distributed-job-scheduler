from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.organization import OrganizationCreate, OrganizationOut, OrganizationAddUser, OrganizationUserOut
from backend.services.organization import OrganizationService
from backend.routers.auth import get_current_user

router = APIRouter(prefix="/organizations", tags=["Organizations"])

@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def create_org(
    schema: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new organization where the operator user becomes its administrator."""
    return OrganizationService.create_organization(db, schema, current_user.id)

@router.get("", response_model=List[OrganizationOut])
def list_orgs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all organizations that the current user belongs to."""
    return OrganizationService.list_user_organizations(db, current_user.id)

@router.post("/{org_id}/users", response_model=OrganizationUserOut, status_code=status.HTTP_201_CREATED)
def add_user_to_org(
    org_id: UUID,
    schema: OrganizationAddUser,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Invite/Add a user by email to an organization. Requires organization administrator privilege."""
    membership = OrganizationService.add_user_to_organization(db, org_id, schema, current_user.id)
    # Return user details mapped to OrganizationUserOut
    from backend.database.models import User as DBUser
    user = db.query(DBUser).filter(DBUser.id == membership.user_id).first()
    return {
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": membership.role,
        "created_at": membership.created_at
    }

@router.get("/{org_id}/users", response_model=List[OrganizationUserOut])
def list_org_users(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all users within the specified organization."""
    return OrganizationService.list_organization_users(db, org_id, current_user.id)
