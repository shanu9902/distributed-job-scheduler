from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from uuid import UUID

from backend.database.models import Project
from backend.schemas.project import ProjectCreate
from backend.services.organization import OrganizationService

class ProjectService:
    @staticmethod
    def create_project(db: Session, org_id: UUID, schema: ProjectCreate, user_id: UUID) -> Project:
        """Create a new project in the specified organization. User must belong to the organization."""
        # Verify membership (any role is allowed to create projects or restrict to org admin, let's allow all members)
        OrganizationService.check_membership(db, org_id, user_id)
        
        project = Project(
            organization_id=org_id,
            name=schema.name,
            description=schema.description
        )
        db.add(project)
        db.commit()
        db.refresh(project)
        return project

    @staticmethod
    def list_projects(db: Session, org_id: UUID, user_id: UUID):
        """List all projects inside an organization. User must belong to the organization."""
        OrganizationService.check_membership(db, org_id, user_id)
        return db.query(Project).filter(Project.organization_id == org_id).all()

    @staticmethod
    def get_project(db: Session, project_id: UUID, user_id: UUID) -> Project:
        """Retrieve a specific project. User must belong to the project's organization."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found."
            )
            
        # Verify user is a member of the project's parent organization
        OrganizationService.check_membership(db, project.organization_id, user_id)
        return project
