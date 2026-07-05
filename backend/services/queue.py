from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from uuid import UUID
from typing import List

from backend.database.models import Queue, RetryPolicy, Project, Job, JobStatus, DeadLetterQueue, DLQStatus
from backend.schemas.queue import QueueCreate, QueueUpdate, RetryPolicyCreate
from backend.services.project import ProjectService

class QueueService:
    @staticmethod
    def create_retry_policy(db: Session, project_id: UUID, schema: RetryPolicyCreate, user_id: UUID) -> RetryPolicy:
        """Create a new retry policy for a project. Verifies project access."""
        # This will raise 404/403 if project doesn't exist or user lacks access
        ProjectService.get_project(db, project_id, user_id)
        
        policy = RetryPolicy(
            project_id=project_id,
            name=schema.name,
            strategy=schema.strategy,
            max_retries=schema.max_retries,
            base_delay_seconds=schema.base_delay_seconds,
            max_delay_seconds=schema.max_delay_seconds
        )
        db.add(policy)
        db.commit()
        db.refresh(policy)
        return policy

    @staticmethod
    def list_retry_policies(db: Session, project_id: UUID, user_id: UUID) -> List[RetryPolicy]:
        """List all retry policies in a project."""
        ProjectService.get_project(db, project_id, user_id)
        return db.query(RetryPolicy).filter(RetryPolicy.project_id == project_id).all()

    @staticmethod
    def create_queue(db: Session, project_id: UUID, schema: QueueCreate, user_id: UUID) -> Queue:
        """Create a new queue in a project."""
        project = ProjectService.get_project(db, project_id, user_id)
        
        # Check if queue name is unique within the project
        existing = db.query(Queue).filter(
            Queue.project_id == project_id,
            Queue.name == schema.name
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A queue with name '{schema.name}' already exists in this project."
            )
            
        # Verify retry policy belongs to the project if provided
        if schema.retry_policy_id:
            policy = db.query(RetryPolicy).filter(
                RetryPolicy.id == schema.retry_policy_id,
                RetryPolicy.project_id == project_id
            ).first()
            if not policy:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Retry policy not found in this project."
                )
                
        queue = Queue(
            project_id=project_id,
            name=schema.name,
            priority=schema.priority,
            concurrency_limit=schema.concurrency_limit,
            retry_policy_id=schema.retry_policy_id,
            is_paused=False
        )
        db.add(queue)
        db.commit()
        db.refresh(queue)
        return queue

    @staticmethod
    def list_project_queues(db: Session, project_id: UUID, user_id: UUID) -> List[Queue]:
        """List all queues in a project."""
        ProjectService.get_project(db, project_id, user_id)
        return db.query(Queue).filter(Queue.project_id == project_id).order_by(Queue.priority.desc()).all()

    @staticmethod
    def get_queue(db: Session, queue_id: UUID, user_id: UUID) -> Queue:
        """Get queue and verify user access through the parent project organization."""
        queue = db.query(Queue).filter(Queue.id == queue_id).first()
        if not queue:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Queue not found."
            )
            
        # Verify access through project
        ProjectService.get_project(db, queue.project_id, user_id)
        return queue

    @staticmethod
    def update_queue(db: Session, queue_id: UUID, schema: QueueUpdate, user_id: UUID) -> Queue:
        """Update queue details (priority, concurrency, retry policy, pause/resume)."""
        queue = QueueService.get_queue(db, queue_id, user_id)
        
        if schema.priority is not None:
            queue.priority = schema.priority
            
        if schema.concurrency_limit is not None:
            queue.concurrency_limit = schema.concurrency_limit
            
        if schema.is_paused is not None:
            queue.is_paused = schema.is_paused
            
        if schema.retry_policy_id is not None:
            # Verify retry policy exists in the project
            policy = db.query(RetryPolicy).filter(
                RetryPolicy.id == schema.retry_policy_id,
                RetryPolicy.project_id == queue.project_id
            ).first()
            if not policy:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Retry policy not found in this project."
                )
            queue.retry_policy_id = schema.retry_policy_id
            
        db.commit()
        db.refresh(queue)
        return queue

    @staticmethod
    def get_queue_metrics(db: Session, queue_id: UUID, user_id: UUID) -> dict:
        """Calculate statistics for a specific queue from the database."""
        queue = QueueService.get_queue(db, queue_id, user_id)
        
        # Query total jobs by status in this queue
        status_counts = db.query(
            Job.status, 
            db.func.count(Job.id)
        ).filter(
            Job.queue_id == queue_id
        ).group_by(
            Job.status
        ).all()
        
        counts = {status_name: 0 for status_name in [
            JobStatus.QUEUED, JobStatus.SCHEDULED, JobStatus.CLAIMED, 
            JobStatus.RUNNING, JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.DLQ
        ]}
        
        for status_val, count_val in status_counts:
            counts[status_val] = count_val
            
        # Get count of pending DLQ items
        dlq_count = db.query(DeadLetterQueue).filter(
            DeadLetterQueue.queue_id == queue_id,
            DeadLetterQueue.status == DLQStatus.PENDING
        ).count()
        
        return {
            "queue_id": queue.id,
            "queue_name": queue.name,
            "is_paused": queue.is_paused,
            "concurrency_limit": queue.concurrency_limit,
            "priority": queue.priority,
            "depth": counts[JobStatus.QUEUED],  # Jobs waiting to run
            "running": counts[JobStatus.RUNNING] + counts[JobStatus.CLAIMED],
            "completed": counts[JobStatus.COMPLETED],
            "failed": counts[JobStatus.FAILED],
            "dlq_depth": dlq_count,
            "total_jobs": sum(counts.values())
        }
