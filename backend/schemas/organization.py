from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from uuid import UUID

class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=1, description="Organization name cannot be empty")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Acme Corporation"
                }
            ]
        }
    }

class OrganizationOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class OrganizationAddUser(BaseModel):
    email: EmailStr
    role: str = Field("member", description="Role of the user in the organization (admin or member)")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "email": "collaborator@acme.com",
                    "role": "member"
                }
            ]
        }
    }

class OrganizationUserOut(BaseModel):
    user_id: UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True
