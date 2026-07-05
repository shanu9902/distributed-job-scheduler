from fastapi import status
from datetime import datetime, timedelta
from tests.test_organization import get_auth_headers
from tests.test_queue import setup_project

def setup_project_and_queue(client, headers):
    proj_id = setup_project(client, headers)
    # Create queue
    res_queue = client.post(
        f"/api/v1/projects/{proj_id}/queues",
        json={"name": "default_queue", "priority": 1, "concurrency_limit": 5},
        headers=headers
    )
    return proj_id, res_queue.json()["id"]

def test_job_operations(client):
    headers = get_auth_headers(client, "job_admin@corp.com", "jobpass123")
    proj_id, queue_id = setup_project_and_queue(client, headers)

    # 1. Enqueue Immediate Job
    job_payload = {
        "queue_id": queue_id,
        "name": "http_request",
        "payload": {"url": "https://example.com/api", "method": "GET"},
        "priority": 2,
        "max_retries": 2
    }
    res_job = client.post(f"/api/v1/projects/{proj_id}/jobs", json=job_payload, headers=headers)
    assert res_job.status_code == status.HTTP_201_CREATED
    job = res_job.json()
    assert job["name"] == "http_request"
    assert job["status"] == "queued"
    assert job["priority"] == 2
    job_id = job["id"]

    # 2. Retrieve Job Details
    res_detail = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
    assert res_detail.status_code == status.HTTP_200_OK
    detail = res_detail.json()
    assert detail["id"] == job_id
    assert "executions" in detail
    assert "logs" in detail

    # 3. Enqueue Delayed Job (Scheduled status)
    future_time = datetime.utcnow() + timedelta(minutes=15)
    delayed_payload = {
        "queue_id": queue_id,
        "name": "computation",
        "payload": {"iterations": 10},
        "run_at": future_time.isoformat()
    }
    res_delayed = client.post(f"/api/v1/projects/{proj_id}/jobs", json=delayed_payload, headers=headers)
    assert res_delayed.status_code == status.HTTP_201_CREATED
    delayed_job = res_delayed.json()
    assert delayed_job["status"] == "scheduled"
    delayed_job_id = delayed_job["id"]

    # 4. Cancel a Scheduled Job
    res_cancel = client.post(f"/api/v1/jobs/{delayed_job_id}/cancel", headers=headers)
    assert res_cancel.status_code == status.HTTP_200_OK
    assert res_cancel.json()["status"] == "failed"

    # 5. Create Cron Job
    cron_payload = {
        "queue_id": queue_id,
        "name": "recurring_sync",
        "cron_expression": "*/5 * * * *",
        "payload": {"sync": "all"}
    }
    res_cron = client.post(f"/api/v1/projects/{proj_id}/cron-jobs", json=cron_payload, headers=headers)
    assert res_cron.status_code == status.HTTP_201_CREATED
    cron_job = res_cron.json()
    assert cron_job["name"] == "recurring_sync"
    assert cron_job["cron_expression"] == "*/5 * * * *"
    assert cron_job["is_active"] is True

    # 6. List and filter Jobs
    res_list = client.get(f"/api/v1/projects/{proj_id}/jobs?status=queued", headers=headers)
    assert res_list.status_code == status.HTTP_200_OK
    jobs_list = res_list.json()
    assert len(jobs_list) == 1
    assert jobs_list[0]["id"] == job_id
