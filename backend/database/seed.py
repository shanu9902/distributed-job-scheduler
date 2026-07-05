import logging
from datetime import datetime, timedelta
import uuid

from backend.database.session import engine, Base, SessionLocal
from backend.database.init_db import init_database
from backend.database.models import (
    User, Organization, OrganizationUser, Project, Queue, RetryPolicy,
    Job, JobStatus, JobExecution, JobLog, DeadLetterQueue, CronJob, Batch
)
from backend.utils.security import get_password_hash

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def seed_demo_data():
    logger.info("Purging existing database tables...")
    Base.metadata.drop_all(bind=engine)
    
    logger.info("Initializing fresh schema tables...")
    Base.metadata.create_all(bind=engine)
    
    db = SessionLocal()
    try:
        logger.info("Seeding realistic production demo data...")
        
        # 1. Create Users
        admin_pass = get_password_hash("Password123")
        dev_pass = get_password_hash("Password123")
        
        admin = User(
            email="admin@company.com",
            password_hash=admin_pass,
            full_name="Alex Administrator",
            role="admin"
        )
        developer = User(
            email="developer@company.com",
            password_hash=dev_pass,
            full_name="Devin Developer",
            role="member"
        )
        db.add(admin)
        db.add(developer)
        db.flush()
        
        # 2. Create Organization
        org = Organization(name="Antigravity Operations")
        db.add(org)
        db.flush()
        
        # 3. Associate Users with Org
        db.add(OrganizationUser(organization_id=org.id, user_id=admin.id, role="admin"))
        db.add(OrganizationUser(organization_id=org.id, user_id=developer.id, role="member"))
        
        # 4. Create Project
        proj = Project(
            organization_id=org.id,
            name="E-Commerce Pipeline",
            description="Background worker flows for transaction analytics and notifications."
        )
        db.add(proj)
        db.flush()
        
        # 5. Create Retry Policies
        policy_exp = RetryPolicy(
            project_id=proj.id,
            name="Exponential Backoff Policy",
            strategy="exponential",
            max_retries=3,
            base_delay_seconds=3,
            max_delay_seconds=60
        )
        db.add(policy_exp)
        db.flush()
        
        # 6. Create Queues
        q_critical = Queue(
            project_id=proj.id,
            name="critical_tasks",
            priority=10,
            concurrency_limit=2,
            retry_policy_id=policy_exp.id
        )
        q_default = Queue(
            project_id=proj.id,
            name="default_tasks",
            priority=5,
            concurrency_limit=5,
            retry_policy_id=policy_exp.id
        )
        db.add(q_critical)
        db.add(q_default)
        db.flush()
        
        # 7. Create Completed Jobs
        for i in range(5):
            completed_job = Job(
                queue_id=q_default.id,
                name="computation",
                status=JobStatus.COMPLETED,
                payload={"iterations": 10 + i * 5, "sleep_ms": 10},
                priority=1,
                max_retries=3,
                retry_count=0,
                run_at=datetime.utcnow() - timedelta(minutes=10 - i)
            )
            db.add(completed_job)
            db.flush()
            
            # Add execution and logs
            duration = 120 + i * 15
            exec_entry = JobExecution(
                job_id=completed_job.id,
                status=JobStatus.COMPLETED,
                started_at=completed_job.run_at,
                finished_at=completed_job.run_at + timedelta(milliseconds=duration),
                duration_ms=duration
            )
            db.add(exec_entry)
            db.flush()
            
            db.add(JobLog(
                job_id=completed_job.id,
                execution_id=exec_entry.id,
                log_level="INFO",
                message=f"Starting computation with {completed_job.payload['iterations']} iterations",
                timestamp=completed_job.run_at
            ))
            db.add(JobLog(
                job_id=completed_job.id,
                execution_id=exec_entry.id,
                log_level="INFO",
                message="Computation completed successfully.",
                timestamp=completed_job.run_at + timedelta(milliseconds=duration)
            ))

        # 8. Create Failed Job & DLQ Entry
        failed_job = Job(
            queue_id=q_critical.id,
            name="http_request",
            status=JobStatus.DLQ,
            payload={"url": "https://httpbin.org/status/500", "method": "GET", "body": {}},
            priority=2,
            max_retries=3,
            retry_count=3,
            run_at=datetime.utcnow() - timedelta(minutes=5)
        )
        db.add(failed_job)
        db.flush()
        
        for attempt in range(1, 4):
            exec_fail = JobExecution(
                job_id=failed_job.id,
                status=JobStatus.FAILED,
                started_at=failed_job.run_at + timedelta(seconds=attempt * 5),
                finished_at=failed_job.run_at + timedelta(seconds=attempt * 5, milliseconds=50),
                duration_ms=50,
                error_message="HTTP 500: Internal Server Error",
                stack_trace="Traceback (most recent call last):\n  File \"executors.py\", line 45, in execute_http_request\n    raise Exception('HTTP 500: Internal Server Error')"
            )
            db.add(exec_fail)
            db.flush()
            
            db.add(JobLog(
                job_id=failed_job.id,
                execution_id=exec_fail.id,
                log_level="ERROR",
                message=f"Attempt {attempt} failed: HTTP 500: Internal Server Error",
                timestamp=exec_fail.started_at
            ))

        dlq_entry = DeadLetterQueue(
            job_id=failed_job.id,
            queue_id=q_critical.id,
            failed_at=datetime.utcnow() - timedelta(minutes=4),
            error_message="HTTP 500: Internal Server Error",
            stack_trace="Traceback (most recent call last):\n  File \"executors.py\", line 45, in execute_http_request\n    raise Exception('HTTP 500: Internal Server Error')",
            payload=failed_job.payload,
            status="pending"
        )
        db.add(dlq_entry)
        
        # 9. Create Queued and Delayed Jobs
        db.add(Job(
            queue_id=q_default.id,
            name="email_simulation",
            status=JobStatus.QUEUED,
            payload={"to_email": "hello@world.com", "subject": "Welcome!", "failure_rate": 0.0},
            priority=0,
            max_retries=3,
            run_at=datetime.utcnow()
        ))
        db.add(Job(
            queue_id=q_default.id,
            name="computation",
            status=JobStatus.SCHEDULED,
            payload={"iterations": 1000, "sleep_ms": 100},
            priority=0,
            max_retries=3,
            run_at=datetime.utcnow() + timedelta(hours=1)
        ))
        
        # 10. Create Cron Job
        cron_job = CronJob(
            project_id=proj.id,
            queue_id=q_default.id,
            name="hourly_data_sync",
            cron_expression="0 * * * *",
            payload={"action": "sync", "tables": ["users", "transactions"]},
            next_run_at=datetime.utcnow() + timedelta(minutes=45),
            is_active=True
        )
        db.add(cron_job)
        db.flush()
        
        # 11. Create Batch Job
        batch = Batch(
            project_id=proj.id,
            name="EndOfDay Reports Batch",
            status="running"
        )
        db.add(batch)
        db.flush()
        
        # Constituent jobs for the batch
        batch_job_1 = Job(
            queue_id=q_default.id,
            name="computation",
            status=JobStatus.COMPLETED,
            payload={"iterations": 10, "sleep_ms": 50},
            priority=1,
            batch_id=batch.id,
            run_at=datetime.utcnow() - timedelta(minutes=2)
        )
        batch_job_2 = Job(
            queue_id=q_default.id,
            name="email_simulation",
            status=JobStatus.QUEUED,
            payload={"to_email": "manager@company.com", "subject": "EOD Report", "failure_rate": 0.0},
            priority=1,
            batch_id=batch.id,
            run_at=datetime.utcnow()
        )
        db.add(batch_job_1)
        db.add(batch_job_2)
        
        db.commit()
        logger.info("Demo data seeded successfully! Admin: admin@company.com, Password: Password123")
    except Exception as e:
        db.rollback()
        logger.error(f"Error seeding demo data: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    seed_demo_data()
