from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status
from uuid import UUID
from datetime import datetime
from typing import List

from backend.database.models import Batch, Job, JobStatus, Queue
from backend.schemas.batch import BatchCreate
from backend.services.project import ProjectService
from backend.services.job import JobService
from backend.utils.redis_client import redis_client

class BatchService:
    @staticmethod
    def create_batch(db: Session, project_id: UUID, schema: BatchCreate, user_id: UUID) -> Batch:
        """Create a new batch and transactionally enqueue all associated jobs."""
        # 1. Verify project permission
        ProjectService.get_project(db, project_id, user_id)
        
        # 2. Create the Batch record
        batch = Batch(
            project_id=project_id,
            name=schema.name,
            status="pending"
        )
        db.add(batch)
        db.flush()  # Allocate ID
        
        # 3. Create all jobs
        created_jobs = []
        for job_schema in schema.jobs:
            # Re-verify queue belongs to project
            queue = db.query(Queue).filter(Queue.id == job_schema.queue_id).first()
            if not queue or queue.project_id != project_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Queue ID {job_schema.queue_id} does not belong to this project."
                )

            max_retries = job_schema.max_retries
            if max_retries is None:
                max_retries = queue.retry_policy.max_retries if queue.retry_policy else 3

            run_at = job_schema.run_at if job_schema.run_at else datetime.utcnow()
            initial_status = JobStatus.QUEUED if run_at <= datetime.utcnow() else JobStatus.SCHEDULED
            
            job = Job(
                queue_id=job_schema.queue_id,
                name=job_schema.name,
                status=initial_status,
                payload=job_schema.payload,
                priority=job_schema.priority,
                max_retries=max_retries,
                retry_count=0,
                run_at=run_at,
                parent_job_id=job_schema.parent_job_id,
                batch_id=batch.id
            )
            db.add(job)
            created_jobs.append(job)
            
        db.commit()
        db.refresh(batch)
        
        # Trigger worker wake / WebSocket notifications for jobs
        if redis_client:
            for job in created_jobs:
                try:
                    redis_client.publish("job_updates", f"enqueued:{job.id}:{project_id}")
                except Exception:
                    pass
                    
        return batch

    @staticmethod
    def get_batch_details(db: Session, batch_id: UUID, user_id: UUID) -> dict:
        """Fetch batch details and dynamically calculate job state counts and status."""
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if not batch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Batch not found."
            )
            
        # Verify access
        ProjectService.get_project(db, batch.project_id, user_id)
        
        # Get jobs in this batch
        jobs = db.query(Job).filter(Job.batch_id == batch.id).all()
        
        total_jobs = len(jobs)
        completed_jobs = sum(1 for j in jobs if j.status == JobStatus.COMPLETED)
        failed_jobs = sum(1 for j in jobs if j.status in [JobStatus.FAILED, JobStatus.DLQ])
        running_jobs = sum(1 for j in jobs if j.status == JobStatus.RUNNING)
        queued_jobs = sum(1 for j in jobs if j.status in [JobStatus.QUEUED, JobStatus.SCHEDULED, JobStatus.CLAIMED])
        
        # Dynamically determine batch overall status
        if total_jobs == 0:
            overall_status = "completed"
        elif completed_jobs == total_jobs:
            overall_status = "completed"
        elif failed_jobs == total_jobs:
            overall_status = "failed"
        elif running_jobs > 0:
            overall_status = "running"
        elif queued_jobs > 0:
            overall_status = "running" if (completed_jobs > 0 or failed_jobs > 0) else "pending"
        else:
            overall_status = "failed" if failed_jobs > 0 else "completed"
            
        # Update batch status in database if changed
        if batch.status != overall_status:
            batch.status = overall_status
            db.commit()
            db.refresh(batch)
            
        return {
            "id": batch.id,
            "project_id": batch.project_id,
            "name": batch.name,
            "status": batch.status,
            "created_at": batch.created_at,
            "updated_at": batch.updated_at,
            "jobs": jobs,
            "total_jobs": total_jobs,
            "completed_jobs": completed_jobs,
            "failed_jobs": failed_jobs,
            "running_jobs": running_jobs,
            "queued_jobs": queued_jobs
        }

    @staticmethod
    def list_batches(db: Session, project_id: UUID, user_id: UUID) -> List[Batch]:
        """List all batches associated with a project."""
        ProjectService.get_project(db, project_id, user_id)
        return db.query(Batch).filter(Batch.project_id == project_id).order_by(Batch.created_at.desc()).all()

    @staticmethod
    def cancel_batch(db: Session, batch_id: UUID, user_id: UUID) -> Batch:
        """Cancel all eligible pending/queued jobs in the batch."""
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if not batch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Batch not found."
            )
            
        # Verify access
        ProjectService.get_project(db, batch.project_id, user_id)
        
        jobs = db.query(Job).filter(Job.batch_id == batch.id).all()
        for job in jobs:
            if job.status in [JobStatus.QUEUED, JobStatus.SCHEDULED]:
                try:
                    JobService.cancel_job(db, job.id, user_id)
                except Exception:
                    pass  # Ignore failure for individual jobs (e.g. status changed concurrently)
                    
        # Update batch status
        db.commit()
        db.refresh(batch)
        return batch
