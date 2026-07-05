from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID

class RetryPolicyCreate(BaseModel):
    name: str = Field(..., min_length=1)
    strategy: str = Field("fixed", description="Strategy type: fixed, linear, or exponential")
    max_retries: int = Field(3, ge=0)
    base_delay_seconds: int = Field(5, ge=1)
    max_delay_seconds: int = Field(60, ge=1)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Exponential Backoff Policy",
                    "strategy": "exponential",
                    "max_retries": 5,
                    "base_delay_seconds": 2,
                    "max_delay_seconds": 120
                }
            ]
        }
    }

class RetryPolicyOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    strategy: str
    max_retries: int
    base_delay_seconds: int
    max_delay_seconds: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class QueueCreate(BaseModel):
    name: str = Field(..., min_length=1)
    priority: int = Field(1, ge=1, description="Queue priority (higher value = higher execution priority)")
    concurrency_limit: int = Field(5, ge=1, description="Max jobs in this queue running concurrently across all workers")
    retry_policy_id: Optional[UUID] = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "critical_notifications",
                    "priority": 10,
                    "concurrency_limit": 3,
                    "retry_policy_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
                }
            ]
        }
    }

class QueueUpdate(BaseModel):
    priority: Optional[int] = Field(None, ge=1)
    concurrency_limit: Optional[int] = Field(None, ge=1)
    retry_policy_id: Optional[UUID] = None
    is_paused: Optional[bool] = None

class QueueOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    priority: int
    concurrency_limit: int
    retry_policy_id: Optional[UUID] = None
    is_paused: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
