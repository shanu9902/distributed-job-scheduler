from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID

class JobCreate(BaseModel):
    queue_id: UUID = Field(..., description="Target Queue ID to dispatch the job to")
    name: str = Field(..., min_length=1, description="Job name/type (e.g., http_request, computation)")
    payload: Dict[str, Any] = Field(..., description="Parameters required by the job executor")
    priority: int = Field(0, description="Job priority offset (combines with queue priority)")
    max_retries: Optional[int] = Field(None, ge=0, description="Override default queue retry policy max retries")
    run_at: Optional[datetime] = Field(None, description="Time to run the job (leave empty for immediate execution)")
    parent_job_id: Optional[UUID] = Field(None, description="ID of a parent job that must complete before this job runs")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "queue_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "name": "http_request",
                    "payload": {
                        "url": "https://httpbin.org/post",
                        "method": "POST",
                        "body": {"foo": "bar"}
                    },
                    "priority": 10,
                    "max_retries": 3,
                    "run_at": "2026-07-05T12:00:00Z",
                    "parent_job_id": "3fa85f64-5717-4562-b3fc-2c963f66afa7"
                }
            ]
        }
    }

class JobOut(BaseModel):
    id: UUID
    queue_id: UUID
    name: str
    status: str
    payload: Dict[str, Any]
    priority: int
    max_retries: int
    retry_count: int
    run_at: datetime
    parent_job_id: Optional[UUID] = None
    batch_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class CronJobCreate(BaseModel):
    queue_id: UUID = Field(..., description="Target Queue ID to dispatch scheduled jobs to")
    name: str = Field(..., min_length=1)
    cron_expression: str = Field(..., min_length=5, description="Valid standard 5-field cron expression")
    payload: Dict[str, Any]

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "queue_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "name": "daily_report_generation",
                    "cron_expression": "0 0 * * *",
                    "payload": {"report_type": "summary", "send_email": True}
                }
            ]
        }
    }

class CronJobOut(BaseModel):
    id: UUID
    project_id: UUID
    queue_id: UUID
    name: str
    cron_expression: str
    payload: Dict[str, Any]
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class JobLogOut(BaseModel):
    id: UUID
    job_id: UUID
    execution_id: UUID
    log_level: str
    message: str
    timestamp: datetime

    class Config:
        from_attributes = True

class JobExecutionOut(BaseModel):
    id: UUID
    job_id: UUID
    worker_id: Optional[str] = None
    status: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    error_message: Optional[str] = None
    stack_trace: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class JobDetailsOut(JobOut):
    executions: List[JobExecutionOut] = []
    logs: List[JobLogOut] = []

    class Config:
        from_attributes = True
