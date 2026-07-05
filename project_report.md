# Distributed Job Scheduler: Software Engineering Project Report

---

## 1. Cover Page

* **Project Title**: Design & Implementation of a Highly Concurrent, Resilient Distributed Job Scheduler
* **Prepared By**: Internship / Backend Engineering Assessment Submission
* **Organization/Institute**: Software Engineering Evaluation Board
* **Date**: July 5, 2026
* **Version**: v1.0.0

---

## 2. Executive Summary

This report presents the design and implementation of a production-ready **Distributed Job Scheduler** engineered with a focus on high concurrency, fault isolation, and horizontal scalability. 

The core objective is to manage the asynchronous execution of background jobs across multiple distributed worker nodes while guaranteeing that no job is executed twice (avoiding race conditions) and no failed job is lost without proper audit trails.

### Major Features Implemented
* **Tenant Isolation**: Hierarchical multi-tenancy grouping resources by Users -> Organizations -> Projects.
* **Concurrency Bounds & Priority Routing**: Strict enforcement of concurrency limits per queue combined with queue-level and job-level priority sorting.
* **Atomic Job Claiming**: Lock-free, collision-free transaction claiming using database row-level locking (`SELECT FOR UPDATE SKIP LOCKED`).
* **Resilient Lifecycle Management**: Dynamic retry backoff policies (Fixed, Linear, Exponential), Dead Letter Queue (DLQ) containment, and a centralized Leader-driven crash recovery loop.
* **Batch Execution**: Transactional enqueueing of bulk jobs with real-time status aggregations and manual cancellation handles.
* **Live Observability**: Real-time event propagation via Redis Pub/Sub to WebSockets, Prometheus metrics export (`/metrics`), detailed dependency-aware health checks (`/health`), and ContextVar-driven Correlation Request IDs for log tracing.

### Technologies Used
* **Backend**: FastAPI (Python 3.11), SQLAlchemy ORM (PostgreSQL engine).
* **Broker & Lock Store**: Redis.
* **Frontend**: React (TypeScript), TailwindCSS styling, Lucide Icons, and Recharts.
* **Infrastructure**: Docker & Docker Compose.

---

## 3. Problem Statement

Modern web applications frequently process tasks that require significant computational, time, or network resources (e.g., generating PDFs, querying third-party APIs, or dispatching batch email sequences). Executing these tasks synchronously on the main application thread causes slow response times, connection timeouts, and system instability under high traffic.

A **Distributed Job Scheduler** addresses these concerns by decoupling job submission from job execution. The main server accepts requests, pushes them into a persistent store, and returns immediately. Worker processes distributed across different servers pick up the jobs asynchronously.

### Challenges Resolved by This Project
* **Double Execution**: Preventing multiple workers from claiming the same job under heavy concurrent load.
* **Resource Contention**: Restricting queues from consuming all system threads (handled by Queue Concurrency Limits).
* **Fault Tolerance**: Ensuring jobs that fail due to network drops or worker node crashes are automatically retried, reclaimed, or moved to a Dead Letter Queue (DLQ).
* **Observability**: Providing trace paths (Correlation IDs) and visual performance charts for running tasks.

---

## 4. Requirements Analysis

### Functional Requirements
* **FR-1**: Users must be able to sign up, log in, and receive secure JWT tokens.
* **FR-2**: Resources must be isolated under tenant boundaries (Organizations -> Projects).
* **FR-3**: Administrators must be able to configure queues, change priority weights, and pause/resume execution.
* **FR-4**: The system must support immediate, delayed, recurring (Cron), and workflow dependency job types.
* **FR-5**: The worker daemon must claim jobs atomically and process them concurrently.
* **FR-6**: The dashboard must show live job executions, worker statuses, and metric throughput charts.

### Non-Functional Requirements
* **NFR-1 (Reliability)**: 100% of jobs must be executed exactly once or routed to the DLQ after exhausting retry limits.
* **NFR-2 (Availability)**: Workers must register heartbeats; if a worker crashes, its jobs must be automatically re-queued.
* **NFR-3 (Performance)**: Claim operations must be non-blocking (`SKIP LOCKED`) to optimize throughput.
* **NFR-4 (Scalability)**: Worker nodes must scale horizontally without configuration changes.

### User Roles
* **Admin**: Full control over Organizations, Projects, Queues, Retry Policies, and DLQ management.
* **Member**: Read-only access to dashboard statistics, logs, and job definitions.

### System Constraints & Assumptions
* Relies on a shared relational database (PostgreSQL) for transactional consistency of job states.
* Assumes Redis is available for distributed locking and WebSocket pub/sub message propagation.

---

## 5. System Architecture

The architecture separates the web request layer, worker executors, and data storage systems.

```mermaid
graph TD
    UI[React Web Dashboard]
    API[FastAPI App Server]
    Worker[Worker Daemon Node]
    DB[(PostgreSQL Database)]
    Redis[(Redis PubSub & Lock Store)]
    Prom[Prometheus Server]

    UI -->|REST / JWT| API
    UI -->|WebSocket Connection| API
    API -->|Read/Write state| DB
    API -->|Publish Events| Redis
    Worker -->|Atomic Poll / Claims| DB
    Worker -->|Heartbeats & Locks| Redis
    Prom -->|Scrape /metrics| API
```

### Request Flow & Job Execution
1. **Enqueue**: The client POSTs a job request containing payload parameters.
2. **Transaction**: The API server validates credentials and inserts the job row into PostgreSQL with state `queued`.
3. **Notify**: The API publishes an event to Redis (`job_updates`).
4. **Poll**: The Worker Daemon runs an event loop. It selects unpaused queues by priority and uses a transaction to claim the job.
5. **Execution**: The worker spawns an asynchronous execution thread, writes progress logs, and transitions status.
6. **Live Broadcast**: The worker publishes results to Redis, which forwards the update to active WebSockets.

---

## 6. Component Diagram

```mermaid
graph TB
    subgraph Frontend Client
        App[App.tsx Dashboard]
        API_Client[Axios API Client]
        WS_Client[WebSocket Client]
    end

    subgraph FastAPI Backend
        Route[Router Gateway]
        Auth[Auth Middleware]
        JobService[Job Service]
        BatchService[Batch Service]
        MetricService[Metrics Scraper]
        WS_Router[WebSocket Router]
    end

    subgraph Background Workers
        Daemon[Worker Daemon Loop]
        Claim[Claim Engine]
        Executor[Task Executor]
        CronProc[Cron Dispatcher]
    end

    subgraph Data Layer
        PG[(PostgreSQL Engine)]
        RD[(Redis Cache)]
    end

    API_Client -->|HTTP| Route
    WS_Client -->|WS| WS_Router
    Route --> Auth
    Route --> JobService
    Route --> BatchService
    Route --> MetricService
    Daemon --> Claim
    Claim -->|Atomic Transaction| PG
    Claim -->|Locks| RD
    Daemon --> Executor
    CronProc -->|Enqueue| PG
```

---

## 7. Entity Relationship (ER) Diagram

```mermaid
erDiagram
    USERS ||--o{ ORGANIZATION_MEMBERS : "belongs to"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : "contains"
    ORGANIZATIONS ||--o{ PROJECTS : "hosts"
    PROJECTS ||--o{ QUEUES : "defines"
    PROJECTS ||--o{ BATCHES : "groups"
    PROJECTS ||--o{ RETRY_POLICIES : "applies"
    QUEUES ||--o{ JOBS : "holds"
    BATCHES ||--o{ JOBS : "manages"
    JOBS ||--o{ JOB_EXECUTIONS : "runs"
    JOBS ||--o{ JOB_LOGS : "logs"
    JOBS ||--o| DEAD_LETTER_QUEUE : "moves to"

    USERS {
        uuid id PK
        string email
        string password_hash
        string full_name
        string role
    }
    ORGANIZATIONS {
        uuid id PK
        string name
    }
    PROJECTS {
        uuid id PK
        uuid organization_id FK
        string name
    }
```

---

## 8. Database Schema

### Table: `users`
* **Columns**: `id` (UUID, PK), `email` (VARCHAR, Unique), `password_hash` (VARCHAR), `full_name` (VARCHAR), `role` (VARCHAR), `created_at` (TIMESTAMP).
* **Indexes**: Unique index on `email` to accelerate authentication lookups.
* **Cascade**: Deleting a user deletes their membership references.

### Table: `queues`
* **Columns**: `id` (UUID, PK), `project_id` (UUID, FK), `retry_policy_id` (UUID, FK, Nullable), `name` (VARCHAR), `priority` (INT), `concurrency_limit` (INT), `is_paused` (BOOLEAN).
* **Cascade**: `ON DELETE CASCADE` on `project_id`. Deleting a project purges its queues.

### Table: `jobs`
* **Columns**: `id` (UUID, PK), `queue_id` (UUID, FK), `batch_id` (UUID, FK, Nullable), `parent_job_id` (UUID, FK, Nullable), `name` (VARCHAR), `status` (VARCHAR), `payload` (JSON), `priority` (INT), `retry_count` (INT), `max_retries` (INT), `run_at` (TIMESTAMP), `created_at` (TIMESTAMP).
* **Indexes**: Compound index on `(status, run_at, priority)` to optimize worker claim queries.

---

## 9. API Documentation

### 1. `POST /api/v1/auth/register`
* **Purpose**: Register a new user.
* **Auth Required**: No
* **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "SecretPassword123",
    "full_name": "John Doe"
  }
  ```
* **Response Body (200 OK)**:
  ```json
  {
    "id": "e2a14e9f-846c-4ff6-8c43-23a54d70a844",
    "email": "user@example.com",
    "full_name": "John Doe",
    "role": "member"
  }
  ```

### 2. `POST /api/v1/projects/{proj_id}/jobs`
* **Purpose**: Submit a new background job.
* **Auth Required**: Yes (Bearer JWT Token)
* **Request Body**:
  ```json
  {
    "queue_id": "8c4323a5-4d70-a844-e2a1-4e9f846c4ff6",
    "name": "http_request",
    "payload": {
      "url": "https://httpbin.org/post",
      "method": "POST",
      "body": {}
    },
    "priority": 10,
    "run_at_delay_seconds": 0
  }
  ```
* **Response Body (200 OK)**:
  ```json
  {
    "id": "762bbdfe-4d4e-b8ef-c622-6e41befe4792",
    "status": "queued",
    "run_at": "2026-07-05T11:20:00Z"
  }
  ```

---

## 10. Authentication Flow

```mermaid
sequenceDiagram
    participant Client
    participant Router as Auth Router
    participant DB as PostgreSQL
    participant JWT as Token Utility

    Client->>Router: POST /login (email, password)
    Router->>DB: Query User by email
    DB-->>Router: User record (password_hash)
    Router->>Router: Compare password with bcrypt
    Router->>JWT: Generate Access Token (sub=user_id)
    JWT-->>Router: Signed JWT Token
    Router-->>Client: 200 OK (access_token, token_type)
```

Password hashing is implemented using direct, secure cryptographic bounds via the `bcrypt` python package:
```python
import bcrypt

def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
```

---

## 11. Queue Management Design

Queue configurations control the flow of jobs into workers:
* **Priority**: Workers check queues in order of priority (`priority DESC`). A job on a priority 10 queue will run before a job on a priority 1 queue.
* **Concurrency Limits**: Enforced dynamically. Before selecting a job from a queue, the worker counts active jobs:
  ```python
  active_jobs = db.query(Job).filter(Job.queue_id == queue.id, Job.status.in_(['claimed', 'running'])).count()
  if active_jobs >= queue.concurrency_limit:
      continue  # Skip to next queue
  ```
* **Pause/Resume**: When `is_paused = True`, the queue query filters it out, stopping all claims until it is resumed.

---

## 12. Worker Service Design

```mermaid
sequenceDiagram
    participant Worker as Worker Engine
    participant DB as PostgreSQL
    participant Executor as Task Executor
    participant WS as WebSocket Publisher

    loop Polling Loop (every 1000ms)
        Worker->>DB: Query queues (unpaused, sorted by priority)
        DB-->>Worker: Queues list
        loop For each Queue
            Worker->>DB: Count active jobs
            Note over Worker,DB: If active >= concurrency, skip queue
            Worker->>DB: SELECT FOR UPDATE SKIP LOCKED (next queued job)
            DB-->>Worker: Job record (Locked)
            Worker->>DB: Update job status to CLAIMED
            DB-->>Worker: Commit Transaction
            Worker->>Executor: Spawn async Execution task
            Executor->>DB: Update job status to RUNNING
            Executor->>WS: Publish status update
            Executor->>Executor: Run HTTP/computation task
            Executor->>DB: Update status to COMPLETED / FAILED
            Executor->>WS: Publish state transition
        end
    end
```

### Crash Recovery
Workers run a background task every 30 seconds. It fetches a Redis lock `crash_recovery` to prevent duplicate scans. It queries workers whose `last_heartbeat` is older than 30 seconds, marks them `offline`, and transitions their active jobs back to `queued` for retry.

---

## 13. Retry Mechanism

When a job execution fails, the system triggers the queue's retry strategy:
* **Fixed Delay**: Next execution is scheduled at `now + base_delay`.
* **Linear Backoff**: Next execution is scheduled at `now + (base_delay * retry_count)`.
* **Exponential Backoff**: Next execution is scheduled at `now + min(max_delay, base_delay * (2 ^ (retry_count - 1)))`.

If `retry_count` exceeds the job's `max_retries`, the job status transitions to `dlq`.

---

## 14. Dead Letter Queue

The Dead Letter Queue (DLQ) isolates jobs that cannot be successfully processed.
* **Conditions**: A job enters the DLQ when it exceeds its maximum retry threshold or when a critical worker crash prevents execution recovery.
* **Management**: Through the dashboard, administrators inspect the stack trace inside the `dlq_entries` table. They can choose to:
  * **Re-Enqueue**: Updates status back to `queued` and resets the retry counter.
  * **Delete**: Permanently removes the job record.

---

## 15. Concurrency Handling

High-throughput distributed systems face race conditions if multiple workers claim the same job. This system implements **database-level transactional synchronization**:

```python
# SELECT FOR UPDATE SKIP LOCKED locks the row and tells other queries to ignore it
job = db.query(Job).filter(
    Job.queue_id == queue.id,
    Job.status == JobStatus.QUEUED,
    Job.run_at <= datetime.utcnow()
).order_by(
    Job.priority.desc(),
    Job.created_at.asc()
).with_for_update(skip_locked=True).first()
```

* **Idempotency**: Workers insert unique execution UUIDs to prevent running jobs that have already completed.
* **Redis Locking**: Leader election for recovery tasks is managed with atomic locks in Redis.

---

## 16. Initial Implementation

### Directory Structure
```text
distributed_job_scheduler/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── database/
│   │   ├── init_db.py
│   │   ├── models.py
│   │   ├── seed.py
│   │   └── session.py
│   ├── routers/
│   │   ├── auth.py
│   │   ├── batch.py
│   │   ├── dlq.py
│   │   ├── job.py
│   │   ├── metrics.py
│   │   ├── organization.py
│   │   ├── project.py
│   │   ├── queue.py
│   │   └── ws.py
│   ├── schemas/
│   │   ├── auth.py
│   │   ├── batch.py
│   │   ├── job.py
│   │   ├── organization.py
│   │   ├── project.py
│   │   └── queue.py
│   ├── services/
│   │   ├── batch.py
│   │   └── job.py
│   ├── utils/
│   │   ├── auth.py
│   │   ├── cron.py
│   │   ├── logger.py
│   │   ├── redis_client.py
│   │   └── security.py
│   ├── config.py
│   └── main.py
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── index.css
│   │   └── main.tsx
│   ├── Dockerfile
│   └── package.json
├── worker/
│   ├── cron_scheduler.py
│   ├── executors.py
│   ├── main.py
│   ├── worker_engine.py
│   └── Dockerfile
├── docker-compose.yml
├── locustfile.py
└── README.md
```

---

## 17. Sample Code Explanation

### 1. Request Context Logging (Correlation IDs)
The correlation middleware captures or generates an ID, storing it in an async-safe `ContextVar`:
```python
# backend/main.py
class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        corr_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(corr_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = corr_id
            return response
        finally:
            correlation_id_var.reset(token)
```

### 2. Transactional Batch Enqueuing
Batches insert all jobs inside a single database transaction:
```python
# backend/services/batch.py
def create_batch(db: Session, project_id: str, name: str, jobs_in: list):
    batch = Batch(project_id=project_id, name=name, status="running")
    db.add(batch)
    db.flush() # Generate ID
    
    for job_def in jobs_in:
        job = Job(
            queue_id=job_def.queue_id,
            name=job_def.name,
            payload=job_def.payload,
            status=JobStatus.QUEUED,
            batch_id=batch.id
        )
        db.add(job)
    db.commit()
```

---

## 18. Testing Strategy

The test suite runs integration and unit validations in an isolated SQLite database environment:
* **Unit Tests**: Validates encryption logic, JWT signing duration, and schema model parameters.
* **Integration Tests**: Tests authentication sequences, project scoping restrictions, queue creation, job state transitions, workflows, and concurrent job-claims in the worker engine.
* **Execution**: Run the test suite with:
  ```bash
  pytest -v
  ```

---

## 19. Deployment Architecture

Deployments run inside Docker environments using multi-stage builds.

```mermaid
graph TD
    Compose[Docker Compose Coordinator]
    PostgresCon[Postgres Container - Port 5432]
    RedisCon[Redis Container - Port 6379]
    BackendCon[FastAPI API Container - Port 8000]
    WorkerCon[Worker Daemon Container]
    FrontendCon[Nginx Frontend Container - Port 80]

    Compose --> PostgresCon
    Compose --> RedisCon
    Compose --> BackendCon
    Compose --> WorkerCon
    Compose --> FrontendCon
    
    FrontendCon -->|Forward API| BackendCon
    BackendCon --> PostgresCon
    BackendCon --> RedisCon
    WorkerCon --> PostgresCon
    WorkerCon --> RedisCon
```

---

## 20. Design Trade-offs

* **PostgreSQL over MongoDB**: Relational transactional consistency is critical for state locking. MongoDB lacks a built-in equivalent to `SKIP LOCKED` that performs under high concurrency without custom application locks.
* **Redis and Database Separation**: Redis is used for high-frequency volatile structures (WebSockets, rate limits, heartbeats) to prevent writing heavy write-loads to the SQL engine, while PostgreSQL maintains persistent state data.
* **SQLAlchemy ORM**: Introduced database abstraction layer allowing the team to test utilizing lightweight local SQLite database runtimes while deploying to PostgreSQL in production environments.

---

## 21. Future Enhancements

* **Clustering Scheduler Leaders**: Distribute cron-job evaluation across worker leaders to prevent single points of failure.
* **Grafana Dashboards**: Deploy Prometheus scraping targets to Grafana dashboards to monitor container resource trends.
* **Message Broker support (RabbitMQ)**: Integrate AMQP queues to support push-based job dispatches directly to worker listeners rather than database polling.
