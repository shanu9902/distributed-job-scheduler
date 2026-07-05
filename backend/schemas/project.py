from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, description="Project name cannot be empty")
    description: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "ETL Data Pipeline",
                    "description": "Processes daily ingest logs and stores to analytical database"
                }
            ]
        }
    }

class ProjectOut(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
