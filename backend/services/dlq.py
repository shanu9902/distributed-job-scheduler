from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from uuid import UUID
from datetime import datetime

from backend.database.models import DeadLetterQueue, Job, JobStatus, Queue, DLQStatus
from backend.services.project import ProjectService

class DLQService:
    @staticmethod
    def list_dlq(db: Session, project_id: UUID, user_id: UUID):
        """List all Dead Letter Queue entries in a project."""
        ProjectService.get_project(db, project_id, user_id)
        
        return db.query(DeadLetterQueue).join(Queue).filter(
            Queue.project_id == project_id,
            DeadLetterQueue.status == DLQStatus.PENDING
        ).order_by(DeadLetterQueue.failed_at.desc()).all()

    @staticmethod
    def retry_dlq_job(db: Session, dlq_id: UUID, user_id: UUID) -> Job:
        """Retry a job in the DLQ. Re-enqueues it and resets its retry counters."""
        dlq_entry = db.query(DeadLetterQueue).filter(
            DeadLetterQueue.id == dlq_id,
            DeadLetterQueue.status == DLQStatus.PENDING
        ).first()
        
        if not dlq_entry:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="DLQ entry not found or already processed."
            )
            
        # Verify access through project
        queue = db.query(Queue).filter(Queue.id == dlq_entry.queue_id).first()
        ProjectService.get_project(db, queue.project_id, user_id)
        
        job = db.query(Job).filter(Job.id == dlq_entry.job_id).first()
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Original job not found."
            )
            
        # Reset job state to queued
        job.status = JobStatus.QUEUED
        job.retry_count = 0
        job.run_at = datetime.utcnow()
        job.updated_at = datetime.utcnow()
        
        # Mark DLQ entry as retried
        dlq_entry.status = DLQStatus.RETRIED
        
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def delete_dlq_job(db: Session, dlq_id: UUID, user_id: UUID) -> dict:
        """Permanently delete a DLQ record (purging the audit row)."""
        dlq_entry = db.query(DeadLetterQueue).filter(DeadLetterQueue.id == dlq_id).first()
        if not dlq_entry:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="DLQ entry not found."
            )
            
        # Verify access
        queue = db.query(Queue).filter(Queue.id == dlq_entry.queue_id).first()
        ProjectService.get_project(db, queue.project_id, user_id)
        
        db.delete(dlq_entry)
        db.commit()
        return {"detail": "DLQ entry successfully deleted."}
