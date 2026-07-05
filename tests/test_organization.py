from fastapi import status

def get_auth_headers(client, email, password, full_name="Test User"):
    # Register
    client.post("/api/v1/auth/register", json={
        "email": email,
        "password": password,
        "full_name": full_name
    })
    # Login
    res = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": password
    })
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_organizations_and_projects(client):
    # 1. Setup authenticated headers
    headers = get_auth_headers(client, "admin@corp.com", "securepass123")
    
    # 2. Create organization
    org_payload = {"name": "Acme Corp"}
    response = client.post("/api/v1/organizations", json=org_payload, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED
    org = response.json()
    assert org["name"] == "Acme Corp"
    org_id = org["id"]

    # 3. Create project
    proj_payload = {"name": "Scheduler Engine", "description": "High throughput job runner"}
    response = client.post(f"/api/v1/organizations/{org_id}/projects", json=proj_payload, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED
    proj = response.json()
    assert proj["name"] == "Scheduler Engine"
    proj_id = proj["id"]

    # 4. List organizations
    list_orgs = client.get("/api/v1/organizations", headers=headers)
    assert list_orgs.status_code == status.HTTP_200_OK
    assert len(list_orgs.json()) == 1
    assert list_orgs.json()[0]["name"] == "Acme Corp"

    # 5. List projects
    list_projs = client.get(f"/api/v1/organizations/{org_id}/projects", headers=headers)
    assert list_projs.status_code == status.HTTP_200_OK
    assert len(list_projs.json()) == 1
    assert list_projs.json()[0]["name"] == "Scheduler Engine"
