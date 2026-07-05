# Distributed Job Scheduler

A production-ready, highly concurrent, resilient **Distributed Job Scheduler** built with **FastAPI**, **SQLAlchemy (PostgreSQL)**, **Redis**, and **React (TypeScript)**. 

Designed to support asynchronous background execution, atomic task claiming, custom retry backoff policies, dead letter queue (DLQ) containment, transaction-isolated batch enqueuing, and live observability metrics via WebSockets and Prometheus.

---

## 🏛️ System Architecture

The system is split into decoupled layers to ensure scalability and high availability:

```mermaid
graph TD
    Client[React Dashboard / REST Clients]
    LB[API Gateway / Load Balancer]
    Backend[FastAPI App Server]
    Worker1[Worker Node 1]
    Worker2[Worker Node 2]
    PG[(PostgreSQL Database)]
    RedisCache[(Redis - Lock/PubSub/Heartbeat)]
    Prom[Prometheus Metrics Scraper]

    Client -->|HTTP / WebSocket| LB
    LB --> Backend
    Backend -->|Write state| PG
    Backend -->|Publish event| RedisCache
    Worker1 -->|Atomic SELECT FOR UPDATE SKIP LOCKED| PG
    Worker1 -->|Register Heartbeat & Lock| RedisCache
    Worker2 -->|Atomic SELECT FOR UPDATE SKIP LOCKED| PG
    Worker2 -->|Register Heartbeat & Lock| RedisCache
    Prom -->|Scrape /metrics| Backend
```

### Key Components

1. **FastAPI Web Server**: Handles REST API requests (CRUD for jobs, queues, batches, authentication), serves WebSockets for live statistics and logs, and exposes Prometheus-compliant `/metrics` and `/health` endpoints.
2. **Worker Services**: Independent, concurrent worker processes that poll PostgreSQL for executable jobs. Workers leverage distributed locks and heartbeats registered in Redis to signal active status and lock processing tasks.
3. **PostgreSQL Database**: Serves as the persistent single-source-of-truth for queues, jobs, batches, and execution history.
4. **Redis Cache & Message Broker**: Manages fast heartbeats, distributed locking keys, and live state updates published to the WebSocket router.

---

## 🗄️ Database Design (Entity Relationship Diagram)

Below is the database schema mapping relationships between key entities:

```mermaid
erDiagram
    USER ||--o{ ORGANIZATION : "belongs to"
    ORGANIZATION ||--o{ PROJECT : "contains"
    PROJECT ||--o{ QUEUE : "has"
    PROJECT ||--o{ BATCH : "groups"
    QUEUE ||--o{ JOB : "enqueues"
    RETRY_POLICY ||--o{ QUEUE : "applies to"
    BATCH ||--o{ JOB : "contains"
    JOB ||--o{ EXECUTION_HISTORY : "executes"
    JOB ||--o| DLQ : "moves to"

    USER {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        string role
        datetime created_at
    }

    ORGANIZATION {
        uuid id PK
        string name
        datetime created_at
    }

    PROJECT {
        uuid id PK
        uuid organization_id FK
        string name
        string description
        datetime created_at
    }

    RETRY_POLICY {
        uuid id PK
        uuid project_id FK
        string name
        string strategy "fixed | linear | exponential"
        int max_retries
        int base_delay_seconds
        int max_delay_seconds
        datetime created_at
    }

    QUEUE {
        uuid id PK
        uuid project_id FK
        uuid retry_policy_id FK "nullable"
        string name
        int priority
        int concurrency_limit
        boolean is_paused
        datetime created_at
    }

    BATCH {
        uuid id PK
        uuid project_id FK
        string name
        string status "pending | running | completed | failed"
        datetime created_at
    }

    JOB {
        uuid id PK
        uuid queue_id FK
        uuid batch_id FK "nullable"
        uuid parent_job_id FK "nullable"
        string name
        string status "queued | scheduled | claimed | running | completed | failed"
        json payload
        int priority
        int retry_count
        int max_retries
        datetime run_at
        datetime created_at
    }

    EXECUTION_HISTORY {
        uuid id PK
        uuid job_id FK
        string worker_id
        string status "completed | failed"
        datetime started_at
        datetime finished_at
        int duration_ms
        string error_message
    }

    DLQ {
        uuid id PK
        uuid job_id FK
        uuid queue_id FK
        datetime failed_at
        string error_message
        string stack_trace
        json payload
    }
```

---

## ⚡ Key Design Decisions & Reliability Mechanics

### 1. Atomic Job Claiming (No Race Conditions)
To prevent multiple workers from pulling and executing the same job, workers perform transaction-isolated database polls:
```sql
SELECT * FROM jobs 
WHERE status = 'queued' AND run_at <= NOW()
ORDER BY priority DESC, created_at ASC 
LIMIT 1 
FOR UPDATE SKIP LOCKED;
```
Using `FOR UPDATE SKIP LOCKED` guarantees that:
* The selected row is locked exclusively for the current worker's transaction.
* Concurrent workers looking for jobs automatically skip locked rows, enabling horizontal scaling without lock-contention bottlenecking.

### 2. Backoff Retry Policies
When a job fails, the scheduler calculates the next retry timestamp using the queue's associated policy:
* **Fixed**: `delay = base_delay`
* **Linear**: `delay = base_delay * retry_count`
* **Exponential**: `delay = min(max_delay, base_delay * (2 ^ (retry_count - 1)))`

If `retry_count` exceeds `max_retries`, the job is automatically moved to the **Dead Letter Queue (DLQ)**.

### 3. Graceful Shutdown & Heartbeats
* **Graceful Shutdown**: Workers listen for termination signals (`SIGINT`, `SIGTERM`). Upon capture, they stop claiming new jobs, allow running jobs to finish within a timeout period, and release/re-enqueue unfinished jobs.
* **Worker Heartbeats**: Workers push heartbeats to Redis every 5 seconds. If a worker stops heartbeating for longer than the timeout period (e.g., 30 seconds due to a crash), a recovery loop claims the dead worker's orphaned running jobs and re-queues them.

### 4. Correlation ID Tracking
The backend applies a middleware injecting a unique `X-Request-ID` to the context variable of every request. This request ID is attached to all structured logs, making it trivial to trace execution flows across the distributed services.

---

## 🔌 API Reference

### 🔐 Authentication
* `POST /api/v1/auth/register` - Create user profile.
* `POST /api/v1/auth/login` - Obtain JWT Access & Refresh Tokens.
* `GET /api/v1/auth/me` - Retrieve current user profile.

### 🏢 Organizations & Projects
* `POST /api/v1/organizations` - Create organization.
* `GET /api/v1/organizations` - List user organizations.
* `POST /api/v1/organizations/{org_id}/projects` - Create project.
* `GET /api/v1/organizations/{org_id}/projects` - List project scope.

### 🚦 Queues & Policies
* `POST /api/v1/projects/{proj_id}/queues` - Add queue.
* `GET /api/v1/projects/{proj_id}/queues` - Retrieve queue statistics.
* `POST /api/v1/queues/{queue_id}/pause` - Pause queue execution.
* `POST /api/v1/queues/{queue_id}/resume` - Resume queue execution.
* `POST /api/v1/projects/{proj_id}/retry-policies` - Add retry parameters.

### ⚙️ Jobs & Batches
* `POST /api/v1/projects/{proj_id}/jobs` - Enqueue immediate/delayed/dependent job.
* `GET /api/v1/projects/{proj_id}/jobs` - Search and list jobs (paginated & filtered).
* `POST /api/v1/jobs/{job_id}/cancel` - Cancel pending job.
* `POST /api/v1/projects/{proj_id}/batches` - Submit transactional batch of jobs.
* `GET /api/v1/batches/{batch_id}` - Retrieve aggregate batch completion status.
* `POST /api/v1/batches/{batch_id}/cancel` - Cancel all pending batch tasks.

### 💀 Dead Letter Queue (DLQ)
* `GET /api/v1/projects/{proj_id}/dlq` - View DLQ entries.
* `POST /api/v1/dlq/{dlq_id}/retry` - Re-enqueue DLQ job.
* `DELETE /api/v1/dlq/{dlq_id}` - Permanently purge DLQ entry.

### 📊 Telemetry & Live Streams
* `GET /health` - Liveness probe checking DB and Redis.
* `GET /metrics` - Prometheus-compliant scraper output.
* `GET /api/v1/projects/{proj_id}/metrics` - Dashboard metrics aggregations.
* `WS /api/v1/ws/dashboard` - WebSocket connection streaming live state transitions.

---

## 🚀 Running Locally with Docker Compose

Ensure Docker and Docker Compose are installed on your system.

### 1. Build and Start Services
Initialize the full infrastructure (Postgres, Redis, Backend, Worker, Frontend):
```bash
docker-compose up --build -d
```

### 2. Seed Demonstration Data
Populate the system with mock users, projects, custom queues, failed tasks, running workers, and active cron jobs:
```bash
docker-compose exec backend python backend/database/seed.py
```

### 3. Access Interfaces
* **Frontend Web Dashboard**: [http://localhost](http://localhost) (Log in with seeded `admin@corp.com` / `adminpass123` or register a new account).
* **Interactive API Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Prometheus Metrics Endpoint**: [http://localhost:8000/metrics](http://localhost:8000/metrics)
* **Health Probe**: [http://localhost:8000/health](http://localhost:8000/health)

---

## 🧪 Testing

### 1. Running Unit & Integration Tests
Ensure dependencies are installed locally in your python virtual environment:
```bash
pip install -r backend/requirements.txt pytest httpx
pytest
```

### 2. Performance Load Testing (Locust)
A load testing script is provided at `locustfile.py`. To execute performance tests under simulated concurrency:
1. Start Locust:
   ```bash
   locust -f locustfile.py
   ```
2. Open the Locust web panel: [http://localhost:8089](http://localhost:8089)
3. Set the target host to `http://localhost:8000` (FastAPI backend port) and simulate user throughput.
