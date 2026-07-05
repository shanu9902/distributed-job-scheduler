import asyncio
import logging
from datetime import datetime
from croniter import croniter

from backend.database.session import SessionLocal
from backend.database.models import CronJob, Job, JobStatus, Queue
from backend.utils.redis_client import acquire_lock, release_lock, redis_client

logger = logging.getLogger(__name__)

class CronScheduler:
    def __init__(self):
        self.running = False

    async def start(self):
        """Starts the cron polling loop."""
        self.running = True
        logger.info("Cron Scheduler Coordinator started.")
        
        while self.running:
            # Poll every 5 seconds
            await asyncio.sleep(5.0)
            
            # Attempt to acquire leader lock for cron scheduler coordination
            # Lock expires in 10s, ensuring another node picks it up if this node crashes
            lock_token = acquire_lock("cron_scheduler_leader", acquire_timeout=1.0, lock_timeout=10.0)
            if not lock_token:
                # Another worker node is currently the cron leader, skip
                continue
                
            db = SessionLocal()
            try:
                # Find all active cron jobs where next_run_at is due
                due_cron_jobs = db.query(CronJob).filter(
                    CronJob.is_active == True,
                    CronJob.next_run_at <= datetime.utcnow()
                ).all()
                
                for cron_job in due_cron_jobs:
                    logger.info(f"Cron trigger fired for job: {cron_job.name} (Expression: {cron_job.cron_expression})")
                    
                    # 1. Enqueue an immediate executable Job instance
                    # Retrieve the target queue to verify it exists
                    queue = db.query(Queue).filter(Queue.id == cron_job.queue_id).first()
                    if not queue:
                        logger.error(f"Cannot enqueue cron job '{cron_job.name}': Target queue '{cron_job.queue_id}' not found.")
                        continue
                        
                    # Set default max retries from queue's policy
                    max_retries = 3
                    if queue.retry_policy:
                        max_retries = queue.retry_policy.max_retries
                        
                    new_job = Job(
                        queue_id=cron_job.queue_id,
                        name=cron_job.name,
                        status=JobStatus.QUEUED,
                        payload=cron_job.payload,
                        priority=0,  # Cron spawned jobs start with default priority
                        max_retries=max_retries,
                        retry_count=0,
                        run_at=datetime.utcnow()
                    )
                    db.add(new_job)
                    
                    # 2. Calculate next run time
                    cron = croniter(cron_job.cron_expression, datetime.utcnow())
                    next_run = cron.get_next(datetime)
                    
                    cron_job.last_run_at = datetime.utcnow()
                    cron_job.next_run_at = next_run
                    
                    db.commit()
                    db.refresh(new_job)
                    
                    # Notify Live WebSockets
                    if redis_client:
                        try:
                            redis_client.publish("job_updates", f"enqueued:{new_job.id}:{queue.project_id}")
                        except Exception:
                            pass
                            
                    logger.info(f"Enqueued cron-job instance '{cron_job.name}' (Job ID: {new_job.id}). Next run: {next_run}")
            except Exception as e:
                db.rollback()
                logger.error(f"Error executing cron scheduler loop: {e}")
            finally:
                db.close()
                # Release lock to allow other nodes to claim leadership on next iteration if needed
                # Actually, we can hold it, but since we release it, it's fair sharing.
                # To prevent flickering leaders, releasing is fine as lock_timeout is 10s.
                release_lock("cron_scheduler_leader", lock_token)

    async def shutdown(self):
        """Stops the cron coordinator loop."""
        logger.info("Shutting down Cron Scheduler...")
        self.running = False
