import uuid
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, ForeignKey, 
    Index, Text, Enum, UniqueConstraint, JSON
)
from sqlalchemy.orm import relationship
from datetime import datetime

from backend.database.session import Base

from sqlalchemy.types import TypeDecorator, CHAR

class GUID(TypeDecorator):
    """Platform-independent GUID type.
    Uses PostgreSQL's UUID type, otherwise uses CHAR(36).
    """
    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            from sqlalchemy.dialects.postgresql import UUID as PG_UUID
            return dialect.type_descriptor(PG_UUID)
        else:
            return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == 'postgresql':
            if isinstance(value, str):
                return uuid.UUID(value)
            return value
        else:
            if isinstance(value, uuid.UUID):
                return str(value)
            return value

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(value)


# System-wide Roles
class UserRole:
    ADMIN = "admin"
    MEMBER = "member"

class OrgUserRole:
    ADMIN = "admin"
    MEMBER = "member"

class JobStatus:
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    CLAIMED = "claimed"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DLQ = "dlq"

class RetryStrategy:
    FIXED = "fixed"
    LINEAR = "linear"
    EXPONENTIAL = "exponential"

class WorkerStatus:
    ACTIVE = "active"
    IDLE = "idle"
    OFFLINE = "offline"

class DLQStatus:
    PENDING = "pending"
    RETRIED = "retried"
    DELETED = "deleted"


class User(Base):
    __tablename__ = "users"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(50), default=UserRole.MEMBER, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    organizations = relationship("OrganizationUser", back_populates="user", cascade="all, delete-orphan")


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    users = relationship("OrganizationUser", back_populates="organization", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="organization", cascade="all, delete-orphan")


class OrganizationUser(Base):
    __tablename__ = "organization_users"

    organization_id = Column(GUID, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role = Column(String(50), default=OrgUserRole.MEMBER, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    organization = relationship("Organization", back_populates="users")
    user = relationship("User", back_populates="organizations")


class Project(Base):
    __tablename__ = "projects"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    organization_id = Column(GUID, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    organization = relationship("Organization", back_populates="projects")
    queues = relationship("Queue", back_populates="project", cascade="all, delete-orphan")
    retry_policies = relationship("RetryPolicy", back_populates="project", cascade="all, delete-orphan")
    cron_jobs = relationship("CronJob", back_populates="project", cascade="all, delete-orphan")
    batches = relationship("Batch", back_populates="project", cascade="all, delete-orphan")


class Batch(Base):
    __tablename__ = "batches"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    project_id = Column(GUID, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    status = Column(String(50), default="pending", nullable=False, index=True)  # pending, running, completed, failed
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="batches")
    jobs = relationship("Job", back_populates="batch")


class RetryPolicy(Base):
    __tablename__ = "retry_policies"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    project_id = Column(GUID, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    strategy = Column(String(50), default=RetryStrategy.FIXED, nullable=False)  # fixed, linear, exponential
    max_retries = Column(Integer, default=3, nullable=False)
    base_delay_seconds = Column(Integer, default=5, nullable=False)
    max_delay_seconds = Column(Integer, default=60, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="retry_policies")
    queues = relationship("Queue", back_populates="retry_policy")


class Queue(Base):
    __tablename__ = "queues"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    project_id = Column(GUID, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    priority = Column(Integer, default=1, nullable=False)  # High values mean high priority
    concurrency_limit = Column(Integer, default=5, nullable=False)
    retry_policy_id = Column(GUID, ForeignKey("retry_policies.id", ondelete="SET NULL"), nullable=True)
    is_paused = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Unique queue name within project
    __table_args__ = (
        UniqueConstraint('project_id', 'name', name='uq_project_queue_name'),
    )

    # Relationships
    project = relationship("Project", back_populates="queues")
    retry_policy = relationship("RetryPolicy", back_populates="queues")
    jobs = relationship("Job", back_populates="queue", cascade="all, delete-orphan")
    cron_jobs = relationship("CronJob", back_populates="queue")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    queue_id = Column(GUID, ForeignKey("queues.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # Name/Type of executor (e.g. http_request)
    status = Column(String(50), default=JobStatus.QUEUED, nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    priority = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    retry_count = Column(Integer, default=0, nullable=False)
    run_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    parent_job_id = Column(GUID, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    batch_id = Column(GUID, ForeignKey("batches.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    queue = relationship("Queue", back_populates="jobs")
    executions = relationship("JobExecution", back_populates="job", cascade="all, delete-orphan")
    logs = relationship("JobLog", back_populates="job", cascade="all, delete-orphan")
    dlq_entries = relationship("DeadLetterQueue", back_populates="job", cascade="all, delete-orphan")
    parent_job = relationship("Job", remote_side=[id], backref="child_jobs")
    batch = relationship("Batch", back_populates="jobs")

    # Composite Index for Polling Claim logic
    # Select jobs that are queued and run_at <= now, ordered by priority desc and created_at asc
    __table_args__ = (
        Index("idx_jobs_claim_polling", "status", "run_at", "priority"),
    )


class CronJob(Base):
    __tablename__ = "cron_jobs"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    project_id = Column(GUID, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    queue_id = Column(GUID, ForeignKey("queues.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    cron_expression = Column(String(100), nullable=False)
    payload = Column(JSON, nullable=False)
    last_run_at = Column(DateTime, nullable=True)
    next_run_at = Column(DateTime, nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="cron_jobs")
    queue = relationship("Queue", back_populates="cron_jobs")


class Worker(Base):
    __tablename__ = "workers"

    id = Column(String(255), primary_key=True)  # Worker hostname/identifier
    name = Column(String(255), nullable=False)
    status = Column(String(50), default=WorkerStatus.ACTIVE, nullable=False, index=True)
    last_heartbeat = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    concurrency_limit = Column(Integer, default=10, nullable=False)
    active_jobs_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    heartbeats = relationship("WorkerHeartbeat", back_populates="worker", cascade="all, delete-orphan")
    executions = relationship("JobExecution", back_populates="worker")


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    worker_id = Column(String(255), ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    cpu_usage = Column(Float, nullable=False)
    memory_usage = Column(Float, nullable=False)
    active_tasks = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    worker = relationship("Worker", back_populates="heartbeats")


class JobExecution(Base):
    __tablename__ = "job_executions"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    job_id = Column(GUID, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(String(255), ForeignKey("workers.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(50), nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    stack_trace = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    job = relationship("Job", back_populates="executions")
    worker = relationship("Worker", back_populates="executions")
    logs = relationship("JobLog", back_populates="execution", cascade="all, delete-orphan")


class JobLog(Base):
    __tablename__ = "job_logs"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    job_id = Column(GUID, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(GUID, ForeignKey("job_executions.id", ondelete="CASCADE"), nullable=True, index=True)
    log_level = Column(String(50), default="INFO", nullable=False)
    message = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    job = relationship("Job", back_populates="logs")
    execution = relationship("JobExecution", back_populates="logs")


class DeadLetterQueue(Base):
    __tablename__ = "dead_letter_queue"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    job_id = Column(GUID, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    queue_id = Column(GUID, ForeignKey("queues.id", ondelete="CASCADE"), nullable=False, index=True)
    failed_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    error_message = Column(Text, nullable=True)
    stack_trace = Column(Text, nullable=True)
    payload = Column(JSON, nullable=False)
    status = Column(String(50), default=DLQStatus.PENDING, nullable=False, index=True)  # pending, retried, deleted

    # Relationships
    job = relationship("Job", back_populates="dlq_entries")
    queue = relationship("Queue")
