from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status
from uuid import UUID
from datetime import datetime
from typing import List, Optional
from croniter import croniter

from backend.database.models import Job, JobStatus, Queue, CronJob, Project, JobExecution, JobLog
from backend.schemas.job import JobCreate, CronJobCreate
from backend.services.queue import QueueService
from backend.services.project import ProjectService
from backend.utils.redis_client import redis_client

class JobService:
    @staticmethod
    def create_job(db: Session, project_id: UUID, schema: JobCreate, user_id: UUID) -> Job:
        """Enqueue a background job (supports immediate, delayed, and dependency-linked jobs)."""
        queue = QueueService.get_queue(db, schema.queue_id, user_id)
        if queue.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The specified queue does not belong to this project."
            )
        
        # Verify parent job dependency if specified
        if schema.parent_job_id:
            parent = db.query(Job).filter(Job.id == schema.parent_job_id).first()
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Parent job dependency not found."
                )
            # Parent must belong to the same project (through its queue)
            parent_queue = db.query(Queue).filter(Queue.id == parent.queue_id).first()
            if parent_queue.project_id != queue.project_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Parent job dependency must belong to the same project."
                )

        # Set default max retries from queue's policy if not overridden
        max_retries = schema.max_retries
        if max_retries is None:
            if queue.retry_policy:
                max_retries = queue.retry_policy.max_retries
            else:
                max_retries = 3  # System fallback default

        # Determine initial status based on delay and dependencies
        run_at = schema.run_at if schema.run_at else datetime.utcnow()
        
        # If it has a parent that is not completed yet, mark it as 'scheduled'
        # workers should only claim jobs that have status='queued', no parent, or parent.status='completed'
        if schema.parent_job_id:
            parent_job = db.query(Job).filter(Job.id == schema.parent_job_id).first()
            if parent_job.status != JobStatus.COMPLETED:
                initial_status = JobStatus.SCHEDULED
            else:
                initial_status = JobStatus.QUEUED if run_at <= datetime.utcnow() else JobStatus.SCHEDULED
        else:
            initial_status = JobStatus.QUEUED if run_at <= datetime.utcnow() else JobStatus.SCHEDULED

        job = Job(
            queue_id=schema.queue_id,
            name=schema.name,
            status=initial_status,
            payload=schema.payload,
            priority=schema.priority,
            max_retries=max_retries,
            retry_count=0,
            run_at=run_at,
            parent_job_id=schema.parent_job_id
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        # Publish event to Redis for immediate WebSockets push & worker wakes
        if redis_client:
            try:
                # Event schema: "event:job_enqueued"
                redis_client.publish("job_updates", f"enqueued:{job.id}:{queue.project_id}")
            except Exception as e:
                # Log error but do not fail enqueuing transaction
                pass

        return job

    @staticmethod
    def create_cron_job(db: Session, project_id: UUID, schema: CronJobCreate, user_id: UUID) -> CronJob:
        """Create a recurring cron-scheduled job."""
        ProjectService.get_project(db, project_id, user_id)
        queue = QueueService.get_queue(db, schema.queue_id, user_id)
        if queue.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The specified queue does not belong to this project."
            )
        
        # Validate cron expression using croniter
        if not croniter.is_valid(schema.cron_expression):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid cron expression: '{schema.cron_expression}'"
            )
            
        # Calculate next execution time
        cron = croniter(schema.cron_expression, datetime.utcnow())
        next_run = cron.get_next(datetime)
        
        cron_job = CronJob(
            project_id=project_id,
            queue_id=schema.queue_id,
            name=schema.name,
            cron_expression=schema.cron_expression,
            payload=schema.payload,
            next_run_at=next_run,
            is_active=True
        )
        db.add(cron_job)
        db.commit()
        db.refresh(cron_job)
        return cron_job

    @staticmethod
    def list_jobs(
        db: Session,
        project_id: UUID,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
        user_id: Optional[UUID] = None
    ) -> List[Job]:
        """List and search jobs in a project with sorting and pagination."""
        ProjectService.get_project(db, project_id, user_id)
        
        # Query jobs belonging to queues of this project
        query = db.query(Job).join(Queue).filter(Queue.project_id == project_id)
        
        if status:
            query = query.filter(Job.status == status)
            
        if search:
            # Case insensitive search on name or status
            query = query.filter(Job.name.ilike(f"%{search}%"))
            
        # Order by run_at descending/priority descending
        return query.order_by(Job.created_at.desc()).offset(offset).limit(limit).all()

    @staticmethod
    def get_job_details(db: Session, job_id: UUID, user_id: UUID) -> Job:
        """Fetch job details including execution logs and worker execution history."""
        job = db.query(Job).options(
            joinedload(Job.executions),
            joinedload(Job.logs)
        ).filter(Job.id == job_id).first()
        
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job not found."
            )
            
        # Verify user has permission to view this job (access to its project)
        queue = db.query(Queue).filter(Queue.id == job.queue_id).first()
        ProjectService.get_project(db, queue.project_id, user_id)
        
        # Sort logs by timestamp ascending
        job.logs.sort(key=lambda x: x.timestamp)
        # Sort executions by started_at descending
        job.executions.sort(key=lambda x: x.started_at, reverse=True)
        
        return job

    @staticmethod
    def cancel_job(db: Session, job_id: UUID, user_id: UUID) -> Job:
        """Cancel a job if it's currently waiting or scheduled."""
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job not found."
            )
            
        # Verify access
        queue = db.query(Queue).filter(Queue.id == job.queue_id).first()
        ProjectService.get_project(db, queue.project_id, user_id)
        
        if job.status not in [JobStatus.QUEUED, JobStatus.SCHEDULED]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot cancel job in status '{job.status}'."
            )
            
        # Mark as failed with canceled message
        job.status = JobStatus.FAILED
        
        # Create execution entry representing cancellation
        exec_entry = JobExecution(
            job_id=job.id,
            status=JobStatus.FAILED,
            started_at=datetime.utcnow(),
            finished_at=datetime.utcnow(),
            duration_ms=0,
            error_message="Job was manually canceled by user."
        )
        db.add(exec_entry)
        
        # Add log
        log_entry = JobLog(
            job_id=job.id,
            execution_id=exec_entry.id,
            log_level="WARNING",
            message="Job manually canceled.",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        
        db.commit()
        db.refresh(job)
        
        if redis_client:
            try:
                redis_client.publish("job_updates", f"canceled:{job.id}:{queue.project_id}")
            except Exception:
                pass
                
        return job
