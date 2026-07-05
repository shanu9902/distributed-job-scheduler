from typing import List, Optional
from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID

from backend.schemas.job import JobCreate, JobOut

class BatchJobCreate(BaseModel):
    queue_id: UUID = Field(..., description="Target Queue ID to dispatch the job to")
    name: str = Field(..., min_length=1, description="Job name/type (e.g., http_request, computation)")
    payload: dict = Field(..., description="Parameters required by the job executor")
    priority: int = Field(0, description="Job priority offset")
    max_retries: Optional[int] = Field(None, ge=0, description="Override default queue retry policy max retries")
    run_at: Optional[datetime] = Field(None, description="Time to run the job")
    parent_job_id: Optional[UUID] = Field(None, description="ID of parent job dependency")

class BatchCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Name or description of the batch")
    jobs: List[BatchJobCreate] = Field(..., min_items=1, description="List of jobs to enqueue in this batch")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Daily Analytics Batch",
                    "jobs": [
                        {
                            "queue_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                            "name": "http_request",
                            "payload": {"url": "https://httpbin.org/post", "method": "POST", "body": {}},
                            "priority": 10
                        },
                        {
                            "queue_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                            "name": "computation",
                            "payload": {"iterations": 100, "sleep_ms": 10},
                            "priority": 5
                        }
                    ]
                }
            ]
        }
    }

class BatchOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class BatchDetailsOut(BatchOut):
    jobs: List[JobOut] = []
    total_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0
    running_jobs: int = 0
    queued_jobs: int = 0

    class Config:
        from_attributes = True
