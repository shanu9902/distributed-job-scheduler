from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from uuid import UUID
from sqlalchemy import func, or_

from backend.database.models import Job, JobStatus, Queue, JobExecution, Worker, WorkerHeartbeat, WorkerStatus
from backend.services.project import ProjectService

class MetricsService:
    @staticmethod
    def get_dashboard_metrics(db: Session, project_id: UUID, user_id: UUID) -> dict:
        """Collect aggregated telemetry and metrics for a project's dashboard."""
        # Validate project access
        ProjectService.get_project(db, project_id, user_id)
        
        # Base query to restrict to queues in this project
        project_queues = db.query(Queue.id).filter(Queue.project_id == project_id).all()
        queue_ids = [q.id for q in project_queues]
        
        if not queue_ids:
            return {
                "queue_depth": 0,
                "jobs_per_minute": 0.0,
                "avg_execution_time_ms": 0.0,
                "success_rate": 0.0,
                "failure_rate": 0.0,
                "retry_rate": 0.0,
                "worker_utilization": 0.0,
                "status_breakdown": {}
            }

        # 1. Status Breakdown & Queue Depth
        status_counts = db.query(
            Job.status, func.count(Job.id)
        ).filter(
            Job.queue_id.in_(queue_ids)
        ).group_by(Job.status).all()
        
        status_map = {status: 0 for status in [
            JobStatus.QUEUED, JobStatus.SCHEDULED, JobStatus.CLAIMED,
            JobStatus.RUNNING, JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.DLQ
        ]}
        for status_val, count in status_counts:
            status_map[status_val] = count
            
        queue_depth = status_map[JobStatus.QUEUED]
        
        # 2. Jobs per minute (throughput) in last 10 minutes
        ten_mins_ago = datetime.utcnow() - timedelta(minutes=10)
        recent_executions = db.query(func.count(JobExecution.id)).join(Job).filter(
            Job.queue_id.in_(queue_ids),
            JobExecution.finished_at >= ten_mins_ago
        ).scalar() or 0
        jobs_per_minute = round(recent_executions / 10.0, 2)
        
        # 3. Average Execution duration (last 24 hours)
        one_day_ago = datetime.utcnow() - timedelta(hours=24)
        avg_duration = db.query(func.avg(JobExecution.duration_ms)).join(Job).filter(
            Job.queue_id.in_(queue_ids),
            JobExecution.status == JobStatus.COMPLETED,
            JobExecution.finished_at >= one_day_ago
        ).scalar() or 0.0
        
        # 4. Success, Failure, and Retry Rates (last 24 hours)
        total_runs = db.query(func.count(JobExecution.id)).join(Job).filter(
            Job.queue_id.in_(queue_ids),
            JobExecution.status.in_([JobStatus.COMPLETED, JobStatus.FAILED]),
            JobExecution.finished_at >= one_day_ago
        ).scalar() or 0
        
        success_runs = db.query(func.count(JobExecution.id)).join(Job).filter(
            Job.queue_id.in_(queue_ids),
            JobExecution.status == JobStatus.COMPLETED,
            JobExecution.finished_at >= one_day_ago
        ).scalar() or 0
        
        success_rate = round((success_runs / total_runs * 100), 2) if total_runs > 0 else 100.0
        failure_rate = round(100.0 - success_rate, 2) if total_runs > 0 else 0.0
        
        # Retry rate: average retry count of jobs modified in last 24h
        avg_retries = db.query(func.avg(Job.retry_count)).filter(
            Job.queue_id.in_(queue_ids),
            Job.updated_at >= one_day_ago
        ).scalar() or 0.0
        
        # 5. Worker utilization
        # Count active vs total workers registered in last 5 minutes
        five_mins_ago = datetime.utcnow() - timedelta(minutes=5)
        total_workers = db.query(Worker).filter(Worker.last_heartbeat >= five_mins_ago).count()
        active_workers = db.query(Worker).filter(
            Worker.last_heartbeat >= five_mins_ago,
            Worker.status == WorkerStatus.ACTIVE,
            Worker.active_jobs_count > 0
        ).count()
        
        worker_utilization = round((active_workers / total_workers * 100), 2) if total_workers > 0 else 0.0
        
        # 6. Detailed Queue Stats list
        queue_metrics = []
        queues = db.query(Queue).filter(Queue.project_id == project_id).all()
        for q in queues:
            q_depth = db.query(Job).filter(Job.queue_id == q.id, Job.status == JobStatus.QUEUED).count()
            q_running = db.query(Job).filter(Job.queue_id == q.id, Job.status.in_([JobStatus.CLAIMED, JobStatus.RUNNING])).count()
            q_failed = db.query(Job).filter(Job.queue_id == q.id, Job.status == JobStatus.FAILED).count()
            
            queue_metrics.append({
                "id": q.id,
                "name": q.name,
                "priority": q.priority,
                "concurrency_limit": q.concurrency_limit,
                "is_paused": q.is_paused,
                "depth": q_depth,
                "running": q_running,
                "failed": q_failed
            })

        # 7. Workers list telemetry
        workers_list = []
        recent_workers = db.query(Worker).filter(Worker.last_heartbeat >= five_mins_ago).all()
        for w in recent_workers:
            # Get latest heartbeat stats
            latest_hb = db.query(WorkerHeartbeat).filter(
                WorkerHeartbeat.worker_id == w.id
            ).order_by(WorkerHeartbeat.timestamp.desc()).first()
            
            workers_list.append({
                "id": w.id,
                "name": w.name,
                "status": w.status,
                "active_jobs_count": w.active_jobs_count,
                "concurrency_limit": w.concurrency_limit,
                "last_heartbeat": w.last_heartbeat,
                "cpu_usage": latest_hb.cpu_usage if latest_hb else 0.0,
                "memory_usage": latest_hb.memory_usage if latest_hb else 0.0
            })
            
        return {
            "queue_depth": queue_depth,
            "jobs_per_minute": jobs_per_minute,
            "avg_execution_time_ms": round(avg_duration, 2),
            "success_rate": success_rate,
            "failure_rate": failure_rate,
            "retry_rate": round(avg_retries, 2),
            "worker_utilization": worker_utilization,
            "status_breakdown": status_map,
            "queue_metrics": queue_metrics,
            "workers": workers_list
        }
