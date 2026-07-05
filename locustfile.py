import random
import uuid
from locust import HttpUser, task, between

class SchedulerLoadTestUser(HttpUser):
    wait_time = between(1, 3)
    
    def on_start(self):
        """Simulate user signup and login on startup."""
        self.email = f"loadtest_{uuid.uuid4().hex[:8]}@company.com"
        self.password = "Password123"
        self.headers = {}
        self.project_id = None
        self.queue_id = None
        
        # 1. Register User
        res = self.client.post("/api/v1/auth/register", json={
            "email": self.email,
            "password": self.password,
            "full_name": "Load Test Runner"
        })
        if res.status_code != 200:
            # Fallback to signing in if already exists
            pass
            
        # 2. Login User
        res = self.client.post("/api/v1/auth/login", json={
            "email": self.email,
            "password": self.password
        })
        if res.status_code == 200:
            token = res.json()["access_token"]
            self.headers = {"Authorization": f"Bearer {token}"}
            
            # 3. Create Org, Project, and Queue for this user context
            org_res = self.client.post("/api/v1/organizations", json={
                "name": f"Org for {self.email}"
            }, headers=self.headers)
            
            if org_res.status_code == 200:
                org_id = org_res.json()["id"]
                
                # Create Project
                proj_res = self.client.post(f"/api/v1/organizations/{org_id}/projects", json={
                    "name": "Load Test Project",
                    "description": "Auto-generated during load testing runs."
                }, headers=self.headers)
                
                if proj_res.status_code == 200:
                    self.project_id = proj_res.json()["id"]
                    
                    # Create Queue
                    q_res = self.client.post(f"/api/v1/projects/{self.project_id}/queues", json={
                        "name": "performance_tests",
                        "priority": 5,
                        "concurrency_limit": 10
                    }, headers=self.headers)
                    
                    if q_res.status_code == 201:
                        self.queue_id = q_res.json()["id"]

    @task(5)
    def view_dashboard_telemetry(self):
        """Scrape dashboard metrics."""
        if self.project_id:
            self.client.get(
                f"/api/v1/projects/{self.project_id}/metrics",
                headers=self.headers,
                name="/api/v1/projects/[id]/metrics"
            )

    @task(3)
    def list_jobs_paginated(self):
        """Query job lists with pagination and status filters."""
        if self.project_id:
            status_filter = random.choice(["", "queued", "completed", "failed"])
            url = f"/api/v1/projects/{self.project_id}/jobs?limit=20&offset=0"
            if status_filter:
                url += f"&status={status_filter}"
            self.client.get(
                url,
                headers=self.headers,
                name="/api/v1/projects/[id]/jobs"
            )

    @task(4)
    def enqueue_http_job(self):
        """Enqueue an individual background job."""
        if self.project_id and self.queue_id:
            self.client.post(
                f"/api/v1/projects/{self.project_id}/jobs",
                json={
                    "queue_id": self.queue_id,
                    "name": "http_request",
                    "payload": {
                        "url": "https://httpbin.org/delay/1",
                        "method": "GET"
                    },
                    "priority": random.randint(1, 10)
                },
                headers=self.headers,
                name="/api/v1/projects/[id]/jobs"
            )

    @task(2)
    def enqueue_batch_jobs(self):
        """Enqueue a batch transaction of jobs."""
        if self.project_id and self.queue_id:
            self.client.post(
                f"/api/v1/projects/{self.project_id}/batches",
                json={
                    "name": f"Batch Log Sync {uuid.uuid4().hex[:6]}",
                    "jobs": [
                        {
                            "queue_id": self.queue_id,
                            "name": "computation",
                            "payload": {"iterations": 5, "sleep_ms": 10},
                            "priority": 1
                        },
                        {
                            "queue_id": self.queue_id,
                            "name": "email_simulation",
                            "payload": {"to_email": "loadtest@comp.com", "subject": "alert"},
                            "priority": 1
                        }
                    ]
                },
                headers=self.headers,
                name="/api/v1/projects/[id]/batches"
            )

    @task(1)
    def get_system_health(self):
        """Check direct system health check endpoint."""
        self.client.get("/health")
