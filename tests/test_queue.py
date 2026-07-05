from fastapi import status
from tests.test_organization import get_auth_headers

def setup_project(client, headers):
    # Create Org
    res_org = client.post("/api/v1/organizations", json={"name": "Org Unit"}, headers=headers)
    org_id = res_org.json()["id"]
    # Create Project
    res_proj = client.post(f"/api/v1/organizations/{org_id}/projects", json={"name": "Project Delta"}, headers=headers)
    return res_proj.json()["id"]

def test_queues_and_policies(client):
    headers = get_auth_headers(client, "queue_admin@corp.com", "queuepass123")
    proj_id = setup_project(client, headers)

    # 1. Create a Retry Policy
    policy_payload = {
        "name": "Exponential Backoff Policy",
        "strategy": "exponential",
        "max_retries": 4,
        "base_delay_seconds": 2,
        "max_delay_seconds": 30
    }
    res_policy = client.post(f"/api/v1/projects/{proj_id}/retry-policies", json=policy_payload, headers=headers)
    assert res_policy.status_code == status.HTTP_201_CREATED
    policy = res_policy.json()
    assert policy["name"] == "Exponential Backoff Policy"
    assert policy["strategy"] == "exponential"
    policy_id = policy["id"]

    # 2. Create a Queue
    queue_payload = {
        "name": "high_priority_queue",
        "priority": 10,
        "concurrency_limit": 8,
        "retry_policy_id": policy_id
    }
    res_queue = client.post(f"/api/v1/projects/{proj_id}/queues", json=queue_payload, headers=headers)
    assert res_queue.status_code == status.HTTP_201_CREATED
    queue = res_queue.json()
    assert queue["name"] == "high_priority_queue"
    assert queue["priority"] == 10
    assert queue["concurrency_limit"] == 8
    assert queue["is_paused"] is False
    queue_id = queue["id"]

    # 3. Update Queue (Pause it)
    res_pause = client.post(f"/api/v1/queues/{queue_id}/pause", headers=headers)
    assert res_pause.status_code == status.HTTP_200_OK
    assert res_pause.json()["is_paused"] is True

    # 4. Resume Queue
    res_resume = client.post(f"/api/v1/queues/{queue_id}/resume", headers=headers)
    assert res_resume.status_code == status.HTTP_200_OK
    assert res_resume.json()["is_paused"] is False

    # 5. List Queues
    res_list = client.get(f"/api/v1/projects/{proj_id}/queues", headers=headers)
    assert res_list.status_code == status.HTTP_200_OK
    assert len(res_list.json()) == 1
    assert res_list.json()[0]["name"] == "high_priority_queue"
