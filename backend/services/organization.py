from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from uuid import UUID

from backend.database.models import Organization, OrganizationUser, User, OrgUserRole
from backend.schemas.organization import OrganizationCreate, OrganizationAddUser

class OrganizationService:
    @staticmethod
    def create_organization(db: Session, schema: OrganizationCreate, user_id: UUID) -> Organization:
        """Create a new organization and make the creator the admin of it."""
        org = Organization(name=schema.name)
        db.add(org)
        db.flush()  # Generate UUID
        
        # Add creator as admin
        membership = OrganizationUser(
            organization_id=org.id,
            user_id=user_id,
            role=OrgUserRole.ADMIN
        )
        db.add(membership)
        db.commit()
        db.refresh(org)
        return org

    @staticmethod
    def list_user_organizations(db: Session, user_id: UUID):
        """List all organizations that a user belongs to."""
        memberships = db.query(OrganizationUser).filter(OrganizationUser.user_id == user_id).all()
        return [membership.organization for membership in memberships]

    @staticmethod
    def add_user_to_organization(db: Session, org_id: UUID, schema: OrganizationAddUser, operator_id: UUID) -> OrganizationUser:
        """Add another user to the organization by email. Operator must be an organization admin."""
        # 1. Verify operator is admin of this organization
        operator_membership = db.query(OrganizationUser).filter(
            OrganizationUser.organization_id == org_id,
            OrganizationUser.user_id == operator_id
        ).first()
        
        if not operator_membership or operator_membership.role != OrgUserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can add users."
            )
            
        # 2. Get user to add
        target_user = db.query(User).filter(User.email == schema.email).first()
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User with this email address does not exist."
            )
            
        # 3. Check if user is already a member
        existing_membership = db.query(OrganizationUser).filter(
            OrganizationUser.organization_id == org_id,
            OrganizationUser.user_id == target_user.id
        ).first()
        
        if existing_membership:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member of this organization."
            )
            
        # 4. Add user
        new_membership = OrganizationUser(
            organization_id=org_id,
            user_id=target_user.id,
            role=schema.role
        )
        db.add(new_membership)
        db.commit()
        db.refresh(new_membership)
        return new_membership

    @staticmethod
    def list_organization_users(db: Session, org_id: UUID, operator_id: UUID):
        """List all users belonging to the organization. Operator must be a member."""
        # Check operator membership
        operator_membership = db.query(OrganizationUser).filter(
            OrganizationUser.organization_id == org_id,
            OrganizationUser.user_id == operator_id
        ).first()
        
        if not operator_membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. You are not a member of this organization."
            )
            
        memberships = db.query(OrganizationUser).filter(OrganizationUser.organization_id == org_id).all()
        
        # Build response objects
        users_out = []
        for membership in memberships:
            user = db.query(User).filter(User.id == membership.user_id).first()
            if user:
                users_out.append({
                    "user_id": user.id,
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": membership.role,
                    "created_at": membership.created_at
                })
        return users_out

    @staticmethod
    def check_membership(db: Session, org_id: UUID, user_id: UUID, required_roles=None) -> OrganizationUser:
        """Check if user belongs to organization with optional role checking."""
        membership = db.query(OrganizationUser).filter(
            OrganizationUser.organization_id == org_id,
            OrganizationUser.user_id == user_id
        ).first()
        
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Not a member of this organization."
            )
            
        if required_roles and membership.role not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires role: {required_roles}."
            )
            
        return membership
