import asyncio
import traceback
import psutil
import socket
import logging
from uuid import UUID
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session, aliased
from sqlalchemy import or_

from backend.config import settings
from backend.database.session import SessionLocal
from backend.database.models import (
    Job, JobStatus, Queue, JobExecution, JobLog, DeadLetterQueue,
    Worker, WorkerHeartbeat, WorkerStatus, DLQStatus, RetryStrategy
)
from worker.executors import run_executor
from backend.utils.redis_client import redis_client, acquire_lock, release_lock

logger = logging.getLogger(__name__)

class WorkerEngine:
    def __init__(self, worker_id: Optional[str] = None):
        # Unique identifier for this worker instance (default to hostname)
        self.worker_id = worker_id or f"worker-{socket.gethostname()}-{uuid_suffix()}"
        self.name = f"Worker Node ({self.worker_id})"
        self.max_concurrency = settings.WORKER_CONCURRENCY_LIMIT
        self.poll_interval = settings.WORKER_POLL_INTERVAL_MS / 1000.0
        
        # Concurrency management
        self.active_tasks = set()
        self.running = False
        self.shutting_down = False

    def register_worker(self):
        """Upsert worker status in database."""
        db = SessionLocal()
        try:
            worker = db.query(Worker).filter(Worker.id == self.worker_id).first()
            if not worker:
                worker = Worker(
                    id=self.worker_id,
                    name=self.name,
                    status=WorkerStatus.ACTIVE,
                    last_heartbeat=datetime.utcnow(),
                    concurrency_limit=self.max_concurrency,
                    active_jobs_count=0
                )
                db.add(worker)
            else:
                worker.status = WorkerStatus.ACTIVE
                worker.last_heartbeat = datetime.utcnow()
                worker.active_jobs_count = 0
            db.commit()
            logger.info(f"Registered worker: {self.worker_id}")
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to register worker: {e}")
        finally:
            db.close()

    async def start(self):
        """Start the worker loops."""
        self.running = True
        self.register_worker()
        
        # Spawn heartbeat background task
        self.heartbeat_task = asyncio.create_task(self.heartbeat_loop())
        # Spawn crash recovery background task
        self.recovery_task = asyncio.create_task(self.recovery_loop())
        
        logger.info(f"Worker {self.worker_id} polling loop started...")
        
        while self.running:
            try:
                if self.shutting_down:
                    await asyncio.sleep(0.5)
                    continue

                if len(self.active_tasks) < self.max_concurrency:
                    # Claim a job from the database
                    job = self.poll_and_claim_job()
                    if job:
                        task = asyncio.create_task(self.execute_job_task(job.id))
                        self.active_tasks.add(task)
                        # Remove task from active_tasks when done
                        task.add_done_callback(self.active_tasks.discard)
                    else:
                        # No job available, sleep
                        await asyncio.sleep(self.poll_interval)
                else:
                    # Concurrency limit reached, wait briefly
                    await asyncio.sleep(0.1)
            except Exception as e:
                logger.error(f"Error in worker main loop: {e}")
                await asyncio.sleep(2)

    def poll_and_claim_job(self) -> Optional[Job]:
        """
        Poll database for available jobs, respecting queue priority,
        queue pause states, queue concurrency limits, and parent dependencies.
        Uses SELECT FOR UPDATE SKIP LOCKED for transactional safety.
        """
        db = SessionLocal()
        try:
            # 1. Fetch unpaused queues ordered by queue priority desc
            queues = db.query(Queue).filter(Queue.is_paused == False).order_by(Queue.priority.desc()).all()
            
            for queue in queues:
                # 2. Count active jobs in this queue
                active_count = db.query(Job).filter(
                    Job.queue_id == queue.id,
                    Job.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])
                ).count()
                
                if active_count >= queue.concurrency_limit:
                    continue  # Limit reached for this queue, try next
                
                # 3. Query for a ready job
                # Must be: status == 'queued', run_at <= now,
                # AND (parent_job_id IS NULL OR parent_job.status == 'completed')
                ParentJob = aliased(Job)
                job = db.query(Job).outerjoin(
                    ParentJob, Job.parent_job_id == ParentJob.id
                ).filter(
                    Job.queue_id == queue.id,
                    Job.status == JobStatus.QUEUED,
                    Job.run_at <= datetime.utcnow()
                ).filter(
                    or_(
                        Job.parent_job_id == None,
                        ParentJob.status == JobStatus.COMPLETED
                    )
                ).order_by(
                    Job.priority.desc(),
                    Job.created_at.asc()
                ).with_for_update(skip_locked=True).first()
                
                if job:
                    # Found and locked a job, atomically claim it
                    job.status = JobStatus.CLAIMED
                    job.updated_at = datetime.utcnow()
                    db.commit()
                    
                    # Notify live WebSockets
                    self.publish_job_update(job.id, "claimed", queue.project_id)
                    
                    # Return detached-friendly job info
                    return job
            return None
        except Exception as e:
            db.rollback()
            logger.error(f"Error polling/claiming jobs: {e}")
            return None
        finally:
            db.close()

    async def execute_job_task(self, job_id: UUID):
        """Handles state transitions and triggers executor run."""
        db = SessionLocal()
        execution_id = None
        project_id = None
        
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            if not job or job.status != JobStatus.CLAIMED:
                return
                
            queue = db.query(Queue).filter(Queue.id == job.queue_id).first()
            project_id = queue.project_id
            
            # Transition status: RUNNING
            job.status = JobStatus.RUNNING
            job.updated_at = datetime.utcnow()
            
            # Create execution entry
            execution = JobExecution(
                job_id=job.id,
                worker_id=self.worker_id,
                status=JobStatus.RUNNING,
                started_at=datetime.utcnow()
            )
            db.add(execution)
            db.flush()
            execution_id = execution.id
            db.commit()
            
            self.publish_job_update(job.id, "running", project_id)
            
            # Create log callbacks
            log_callback = self.make_log_callback(job.id, execution_id)
            log_callback("INFO", f"Job execution started on worker {self.worker_id}")
            
            # Run executor
            start_time = datetime.utcnow()
            try:
                result = await run_executor(job.name, job.payload, log_callback)
                
                # Success Transition
                finished_time = datetime.utcnow()
                duration = int((finished_time - start_time).total_seconds() * 1000)
                
                # Fetch fresh job to write
                job = db.query(Job).filter(Job.id == job_id).first()
                job.status = JobStatus.COMPLETED
                job.updated_at = finished_time
                
                execution = db.query(JobExecution).filter(JobExecution.id == execution_id).first()
                execution.status = JobStatus.COMPLETED
                execution.finished_at = finished_time
                execution.duration_ms = duration
                
                log_callback("INFO", f"Job completed successfully in {duration}ms. Result: {result}")
                db.commit()
                
                self.publish_job_update(job.id, "completed", project_id)
                
            except Exception as executor_err:
                db.rollback()
                finished_time = datetime.utcnow()
                duration = int((finished_time - start_time).total_seconds() * 1000)
                
                # Handle error/retry policy
                err_msg = str(executor_err)
                stack = traceback.format_exc()
                
                log_callback("ERROR", f"Job execution threw error: {err_msg}")
                self.handle_job_failure(db, job_id, execution_id, err_msg, stack, duration, log_callback)
                
        except Exception as system_err:
            db.rollback()
            logger.error(f"Critical error in job task wrapper for job {job_id}: {system_err}")
        finally:
            db.close()

    def handle_job_failure(self, db: Session, job_id: UUID, execution_id: UUID, 
                           error_msg: str, stack_trace: str, duration: int, log_callback):
        """Evaluates retry policy and shifts job to scheduled retry or Dead Letter Queue."""
        job = db.query(Job).filter(Job.id == job_id).first()
        queue = db.query(Queue).filter(Queue.id == job.queue_id).first()
        
        # Log failure on the execution entry
        execution = db.query(JobExecution).filter(JobExecution.id == execution_id).first()
        execution.status = JobStatus.FAILED
        execution.finished_at = datetime.utcnow()
        execution.duration_ms = duration
        execution.error_message = error_msg
        execution.stack_trace = stack_trace
        
        job.retry_count += 1
        
        # Calculate retry limit
        max_retries = job.max_retries
        
        if job.retry_count <= max_retries:
            # Determine Backoff delay
            policy = queue.retry_policy
            strategy = policy.strategy if policy else RetryStrategy.FIXED
            base_delay = policy.base_delay_seconds if policy else 5
            max_delay = policy.max_delay_seconds if policy else 60
            
            # Backoff calculation
            if strategy == RetryStrategy.LINEAR:
                delay = base_delay * job.retry_count
            elif strategy == RetryStrategy.EXPONENTIAL:
                delay = base_delay * (2 ** (job.retry_count - 1))
            else:  # FIXED
                delay = base_delay
                
            delay = min(delay, max_delay)
            run_at = datetime.utcnow() + timedelta(seconds=delay)
            
            # Transition state back to queued (or scheduled)
            job.status = JobStatus.QUEUED
            job.run_at = run_at
            job.updated_at = datetime.utcnow()
            
            log_callback("WARNING", f"Job failed. Retry attempt {job.retry_count}/{max_retries} scheduled at {run_at} (delay {delay}s)")
            db.commit()
            
            self.publish_job_update(job.id, "queued", queue.project_id)
        else:
            # Enforce DLQ transition
            job.status = JobStatus.DLQ
            job.updated_at = datetime.utcnow()
            
            dlq_entry = DeadLetterQueue(
                job_id=job.id,
                queue_id=job.queue_id,
                failed_at=datetime.utcnow(),
                error_message=error_msg,
                stack_trace=stack_trace,
                payload=job.payload,
                status=DLQStatus.PENDING
            )
            db.add(dlq_entry)
            
            log_callback("ERROR", f"Job exceeded retry limits. Moved to Dead Letter Queue (DLQ).")
            db.commit()
            
            self.publish_job_update(job.id, "dlq", queue.project_id)

    def make_log_callback(self, job_id: UUID, execution_id: UUID):
        """Creates synchronous log callback that writes directly to DB on new connection."""
        def log(level: str, message: str):
            logger_db = SessionLocal()
            try:
                log_entry = JobLog(
                    job_id=job_id,
                    execution_id=execution_id,
                    log_level=level,
                    message=message,
                    timestamp=datetime.utcnow()
                )
                logger_db.add(log_entry)
                logger_db.commit()
                
                # Push log to Redis for live logger feeds
                if redis_client:
                    redis_client.publish("job_logs", f"{job_id}:{level}:{message}")
            except Exception as e:
                logger_db.rollback()
                logger.error(f"Failed to write job log: {e}")
            finally:
                logger_db.close()
        return log

    def publish_job_update(self, job_id: UUID, status: str, project_id: UUID):
        """Publishes job transitions to Redis pub-sub for live WebSockets."""
        if redis_client:
            try:
                redis_client.publish("job_updates", f"{status}:{job_id}:{project_id}")
            except Exception:
                pass

    async def heartbeat_loop(self):
        """Reports system vitals and status to database every heartbeats interval."""
        interval = settings.WORKER_HEARTBEAT_INTERVAL_SECONDS
        while self.running:
            db = SessionLocal()
            try:
                # 1. Update Worker metrics in Workers table
                worker = db.query(Worker).filter(Worker.id == self.worker_id).first()
                if worker:
                    worker.last_heartbeat = datetime.utcnow()
                    worker.status = WorkerStatus.ACTIVE if not self.shutting_down else WorkerStatus.OFFLINE
                    worker.active_jobs_count = len(self.active_tasks)
                    
                # 2. Add Detailed Heartbeat entry
                cpu = psutil.cpu_percent()
                memory = psutil.virtual_memory().percent
                heartbeat = WorkerHeartbeat(
                    worker_id=self.worker_id,
                    cpu_usage=cpu,
                    memory_usage=memory,
                    active_tasks=len(self.active_tasks),
                    timestamp=datetime.utcnow()
                )
                db.add(heartbeat)
                db.commit()
                
                # Publish worker heartbeat to Redis
                if redis_client:
                    redis_client.publish("worker_heartbeats", f"{self.worker_id}:{cpu}:{memory}:{len(self.active_tasks)}")
            except Exception as e:
                db.rollback()
                logger.error(f"Heartbeat loop failed: {e}")
            finally:
                db.close()
            await asyncio.sleep(interval)

    async def recovery_loop(self):
        """
        Scans database periodically under a leader lock to recover
        claimed/running jobs from crashed/offline workers.
        """
        while self.running:
            await asyncio.sleep(30.0) # Scan every 30s
            
            # Try to acquire lock to ensure only one worker node runs recovery
            lock_token = acquire_lock("crash_recovery", acquire_timeout=1.0, lock_timeout=15.0)
            if not lock_token:
                continue
                
            db = SessionLocal()
            try:
                # Find offline workers (heartbeat expired)
                timeout_threshold = datetime.utcnow() - timedelta(seconds=settings.WORKER_CRASH_TIMEOUT_SECONDS)
                offline_workers = db.query(Worker).filter(
                    Worker.status == WorkerStatus.ACTIVE,
                    Worker.last_heartbeat < timeout_threshold
                ).all()
                
                for dead_worker in offline_workers:
                    logger.warning(f"Worker {dead_worker.id} missed heartbeat threshold. Marking offline.")
                    dead_worker.status = WorkerStatus.OFFLINE
                    db.commit()
                    
                    # Find unfinished jobs of this worker
                    zombie_jobs = db.query(Job).filter(
                        Job.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING]),
                        Job.id.in_(
                            db.query(JobExecution.job_id).filter(
                                JobExecution.worker_id == dead_worker.id,
                                JobExecution.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])
                            )
                        )
                    ).all()
                    
                    for job in zombie_jobs:
                        logger.warning(f"Recovering zombie job {job.id} from offline worker {dead_worker.id}")
                        
                        # Set execution state to failed
                        last_exec = db.query(JobExecution).filter(
                            JobExecution.job_id == job.id,
                            JobExecution.worker_id == dead_worker.id,
                            JobExecution.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])
                        ).order_by(JobExecution.started_at.desc()).first()
                        
                        if last_exec:
                            last_exec.status = JobStatus.FAILED
                            last_exec.finished_at = datetime.utcnow()
                            last_exec.error_message = "Worker process terminated unexpectedly (heartbeat timeout)."
                            
                        # Re-schedule or move to DLQ
                        job.retry_count += 1
                        queue = db.query(Queue).filter(Queue.id == job.queue_id).first()
                        max_retries = job.max_retries
                        
                        # Insert recovery log entry
                        rec_log = JobLog(
                            job_id=job.id,
                            execution_id=last_exec.id if last_exec else job.id,
                            log_level="WARNING",
                            message="Job recovered from crashed worker node. Re-evaluating retry policy.",
                            timestamp=datetime.utcnow()
                        )
                        db.add(rec_log)
                        
                        if job.retry_count <= max_retries:
                            job.status = JobStatus.QUEUED
                            job.run_at = datetime.utcnow() + timedelta(seconds=5)
                            logger.info(f"Re-enqueued recovered job {job.id}")
                        else:
                            job.status = JobStatus.DLQ
                            dlq_entry = DeadLetterQueue(
                                job_id=job.id,
                                queue_id=job.queue_id,
                                failed_at=datetime.utcnow(),
                                error_message="Worker crashed and job exceeded maximum recovery retries.",
                                payload=job.payload,
                                status=DLQStatus.PENDING
                            )
                            db.add(dlq_entry)
                            logger.error(f"Moved recovered job {job.id} to DLQ")
                            
                        db.commit()
                        self.publish_job_update(job.id, job.status, queue.project_id)
            except Exception as e:
                db.rollback()
                logger.error(f"Error in crash recovery scanner: {e}")
            finally:
                db.close()
                release_lock("crash_recovery", lock_token)

    async def shutdown(self):
        """Performs a graceful shutdown, releasing active resources."""
        if self.shutting_down:
            return
            
        logger.info("Initiating worker graceful shutdown...")
        self.shutting_down = True
        
        # Stop polling new jobs
        self.running = False
        
        # Cancel heartbeat & recovery loops
        if hasattr(self, 'heartbeat_task'):
            self.heartbeat_task.cancel()
        if hasattr(self, 'recovery_task'):
            self.recovery_task.cancel()
            
        # Update worker state in database to OFFLINE
        db = SessionLocal()
        try:
            worker = db.query(Worker).filter(Worker.id == self.worker_id).first()
            if worker:
                worker.status = WorkerStatus.OFFLINE
                worker.active_jobs_count = 0
            
            # For any jobs currently marked CLAIMED or RUNNING by this worker, 
            # re-enqueue them so another worker picks them up instantly!
            unfinished_jobs = db.query(Job).filter(
                Job.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING]),
                Job.id.in_(
                    db.query(JobExecution.job_id).filter(
                        JobExecution.worker_id == self.worker_id,
                        JobExecution.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])
                    )
                )
            ).all()
            
            for job in unfinished_jobs:
                job.status = JobStatus.QUEUED
                job.run_at = datetime.utcnow()
                # Fail execution record with shutdown trace
                last_exec = db.query(JobExecution).filter(
                    JobExecution.job_id == job.id,
                    JobExecution.worker_id == self.worker_id,
                    JobExecution.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])
                ).order_by(JobExecution.started_at.desc()).first()
                if last_exec:
                    last_exec.status = JobStatus.FAILED
                    last_exec.finished_at = datetime.utcnow()
                    last_exec.error_message = "Worker shutdown gracefully. Job returned to queue."
                
                db.add(JobLog(
                    job_id=job.id,
                    execution_id=last_exec.id if last_exec else job.id,
                    log_level="WARNING",
                    message="Worker shutting down. Re-queuing job.",
                    timestamp=datetime.utcnow()
                ))
                logger.info(f"Re-enqueued job {job.id} due to worker graceful shutdown.")
                
            db.commit()
        except Exception as e:
            db.rollback()
            logger.error(f"Error during worker shutdown database cleanup: {e}")
        finally:
            db.close()
            
        # Wait for active tasks to complete with timeout
        if self.active_tasks:
            logger.info(f"Waiting for {len(self.active_tasks)} active tasks to finish...")
            try:
                await asyncio.wait_for(asyncio.gather(*self.active_tasks, return_exceptions=True), timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("Graceful shutdown timeout exceeded. Force-cancelling outstanding tasks.")
                for task in self.active_tasks:
                    task.cancel()
                    
        logger.info("Worker shutdown complete.")

def uuid_suffix() -> str:
    import uuid
    return str(uuid.uuid4())[:8]
