import asyncio
import uuid
import json
from fastapi import FastAPI, Depends, status, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
import logging

from backend.config import settings
from backend.database.init_db import init_database
from backend.database.session import get_db
from backend.utils.logger import setup_logger, correlation_id_var
from backend.utils.redis_client import redis_client

# Import Routers
from backend.routers.auth import router as auth_router
from backend.routers.organization import router as org_router
from backend.routers.project import router as project_router
from backend.routers.queue import router as queue_router
from backend.routers.job import router as job_router
from backend.routers.dlq import router as dlq_router
from backend.routers.metrics import router as metrics_router
from backend.routers.ws import router as ws_router, redis_pubsub_listener
from backend.routers.batch import router as batch_router

# Setup application logger
logger = setup_logger("api_server")

class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        corr_id = request.headers.get("X-Request-ID")
        if not corr_id:
            corr_id = str(uuid.uuid4())
        
        token = correlation_id_var.set(corr_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = corr_id
            return response
        finally:
            correlation_id_var.reset(token)

app = FastAPI(
    title="Distributed Job Scheduler API",
    description="Production-ready asynchronous background job scheduling and execution engine API.",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json"
)

app.add_middleware(CorrelationIdMiddleware)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For local development orchestration, allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Background tasks tracking
bg_tasks = []

@app.on_event("startup")
async def startup_event():
    logger.info("Starting up API Server...")
    
    # 1. Initialize and Seed database if tables don't exist
    try:
        init_database()
        logger.info("Database bootstrap completed.")
    except Exception as e:
        logger.error(f"Failed to bootstrap database on startup: {e}")
        
    # 2. Run Redis PubSub to WebSocket relay thread/task
    if settings.ENV != "testing":
        loop = asyncio.get_event_loop()
        task = loop.create_task(redis_pubsub_listener())
        bg_tasks.append(task)
        logger.info("Launched background WebSocket pubsub listener.")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down API Server...")
    for task in bg_tasks:
        task.cancel()
    await asyncio.gather(*bg_tasks, return_exceptions=True)
    logger.info("API Server shutdown tasks completed.")

# API Route Registration
api_version_prefix = "/api/v1"
app.include_router(auth_router, prefix=api_version_prefix)
app.include_router(org_router, prefix=api_version_prefix)
app.include_router(project_router, prefix=api_version_prefix)
app.include_router(queue_router, prefix=api_version_prefix)
app.include_router(job_router, prefix=api_version_prefix)
app.include_router(dlq_router, prefix=api_version_prefix)
app.include_router(metrics_router, prefix=api_version_prefix)
app.include_router(ws_router, prefix=api_version_prefix)
app.include_router(batch_router, prefix=api_version_prefix)

@app.get("/", tags=["Health"])
def health_check():
    """Verify application health and availability status."""
    return {
        "status": "healthy",
        "service": "api_server",
        "version": "1.0.0",
        "environment": settings.ENV
    }

@app.get("/health", tags=["Health"])
def health_check_detailed(db: Session = Depends(get_db)):
    """Verify detailed application health, database connectivity, and Redis status."""
    # 1. Test database connection
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as e:
        logger.error(f"Healthcheck DB failure: {e}")

    # 2. Test Redis connection
    redis_ok = False
    if redis_client:
        try:
            redis_client.ping()
            redis_ok = True
        except Exception as e:
            logger.error(f"Healthcheck Redis failure: {e}")

    status_code = status.HTTP_200_OK if (db_ok and redis_ok) else status.HTTP_503_SERVICE_UNAVAILABLE
    
    return Response(
        content=json.dumps({
            "status": "healthy" if (db_ok and redis_ok) else "unhealthy",
            "database": "connected" if db_ok else "disconnected",
            "redis": "connected" if redis_ok else "disconnected",
            "version": "1.0.0"
        }),
        media_type="application/json",
        status_code=status_code
    )

@app.get("/metrics", tags=["Health"])
def prometheus_metrics(db: Session = Depends(get_db)):
    """Export system metrics formatted for Prometheus scraping."""
    lines = []
    
    # 1. Job statistics
    try:
        from backend.database.models import Job, Queue, Project
        job_stats = (
            db.query(Job.status, Queue.name.label("queue_name"), Project.name.label("project_name"), text("count(*)"))
            .join(Queue, Job.queue_id == Queue.id)
            .join(Project, Queue.project_id == Project.id)
            .group_by(Job.status, Queue.name, Project.name)
            .all()
        )
        
        lines.append("# HELP scheduler_jobs_total Total number of jobs by status, queue, and project.")
        lines.append("# TYPE scheduler_jobs_total gauge")
        for status_val, q_name, p_name, cnt in job_stats:
            q_name = q_name.replace('"', '\\"')
            p_name = p_name.replace('"', '\\"')
            lines.append(f'scheduler_jobs_total{{status="{status_val}",queue="{q_name}",project="{p_name}"}} {cnt}')
    except Exception as e:
        logger.error(f"Failed to query job stats for Prometheus metrics: {e}")

    # 2. Queue depth (only queued status)
    try:
        from backend.database.models import Job, Queue, Project, JobStatus
        queue_depths = (
            db.query(Queue.name.label("queue_name"), Project.name.label("project_name"), text("count(*)"))
            .join(Job, Job.queue_id == Queue.id)
            .join(Project, Queue.project_id == Project.id)
            .filter(Job.status == JobStatus.QUEUED)
            .group_by(Queue.name, Project.name)
            .all()
        )
        
        lines.append("# HELP scheduler_queue_depth Count of jobs in 'queued' status.")
        lines.append("# TYPE scheduler_queue_depth gauge")
        for q_name, p_name, cnt in queue_depths:
            q_name = q_name.replace('"', '\\"')
            p_name = p_name.replace('"', '\\"')
            lines.append(f'scheduler_queue_depth{{queue="{q_name}",project="{p_name}"}} {cnt}')
    except Exception as e:
        logger.error(f"Failed to query queue depths for Prometheus metrics: {e}")

    # 3. Worker telemetry
    try:
        from backend.database.models import Worker, WorkerHeartbeat
        workers = db.query(Worker).all()
        
        lines.append("# HELP scheduler_worker_cpu_usage CPU usage percentage of the worker process.")
        lines.append("# TYPE scheduler_worker_cpu_usage gauge")
        lines.append("# HELP scheduler_worker_memory_usage Memory usage percentage of the worker process.")
        lines.append("# TYPE scheduler_worker_memory_usage gauge")
        lines.append("# HELP scheduler_worker_active_tasks Count of active tasks currently running on the worker.")
        lines.append("# TYPE scheduler_worker_active_tasks gauge")
        
        for w in workers:
            w_id = w.id.replace('"', '\\"')
            hb = db.query(WorkerHeartbeat).filter(WorkerHeartbeat.worker_id == w.id).order_by(WorkerHeartbeat.timestamp.desc()).first()
            cpu = hb.cpu_usage if hb else 0.0
            mem = hb.memory_usage if hb else 0.0
            tasks = hb.active_tasks if hb else 0
            
            lines.append(f'scheduler_worker_cpu_usage{{worker_id="{w_id}"}} {cpu}')
            lines.append(f'scheduler_worker_memory_usage{{worker_id="{w_id}"}} {mem}')
            lines.append(f'scheduler_worker_active_tasks{{worker_id="{w_id}"}} {tasks}')
    except Exception as e:
        logger.error(f"Failed to query worker stats for Prometheus metrics: {e}")
        
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain; version=0.0.4"
    )
