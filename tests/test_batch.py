from fastapi import status
from tests.test_organization import get_auth_headers
from tests.test_job import setup_project_and_queue

def test_batch_operations(client):
    headers = get_auth_headers(client, "batch_admin@corp.com", "batchpass123")
    proj_id, queue_id = setup_project_and_queue(client, headers)

    # 1. Enqueue Batch
    batch_payload = {
        "name": "EOD Notification Batch",
        "jobs": [
            {
                "queue_id": queue_id,
                "name": "email_simulation",
                "payload": {"to_email": "user1@corp.com", "subject": "Alert"},
                "priority": 5
            },
            {
                "queue_id": queue_id,
                "name": "email_simulation",
                "payload": {"to_email": "user2@corp.com", "subject": "Alert"},
                "priority": 2
            }
        ]
    }
    res_batch = client.post(f"/api/v1/projects/{proj_id}/batches", json=batch_payload, headers=headers)
    assert res_batch.status_code == status.HTTP_201_CREATED
    batch = res_batch.json()
    assert batch["name"] == "EOD Notification Batch"
    assert batch["status"] == "pending"
    batch_id = batch["id"]

    # 2. Get Batch Details
    res_details = client.get(f"/api/v1/batches/{batch_id}", headers=headers)
    assert res_details.status_code == status.HTTP_200_OK
    details = res_details.json()
    assert details["id"] == batch_id
    assert details["total_jobs"] == 2
    assert len(details["jobs"]) == 2
    assert details["jobs"][0]["name"] == "email_simulation"
    assert details["jobs"][0]["batch_id"] == batch_id

    # 3. List Batches
    res_list = client.get(f"/api/v1/projects/{proj_id}/batches", headers=headers)
    assert res_list.status_code == status.HTTP_200_OK
    batches = res_list.json()
    assert len(batches) == 1
    assert batches[0]["id"] == batch_id

    # 4. Cancel Batch
    res_cancel = client.post(f"/api/v1/batches/{batch_id}/cancel", headers=headers)
    assert res_cancel.status_code == status.HTTP_200_OK
    
    # After cancellation, details status should show failed (all jobs cancelled)
    res_details_after = client.get(f"/api/v1/batches/{batch_id}", headers=headers)
    assert res_details_after.json()["status"] == "failed"
