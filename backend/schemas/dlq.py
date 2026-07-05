from typing import Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime
from uuid import UUID

class DLQOut(BaseModel):
    id: UUID
    job_id: UUID
    queue_id: UUID
    failed_at: datetime
    error_message: Optional[str] = None
    stack_trace: Optional[str] = None
    payload: Dict[str, Any]
    status: str

    class Config:
        from_attributes = True
