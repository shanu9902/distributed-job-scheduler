from fastapi import status

def test_user_registration_and_login(client):
    # 0. Register bootstrap user (first user gets admin role)
    bootstrap_payload = {
        "email": "bootstrap@test.com",
        "password": "strongpassword123",
        "full_name": "Bootstrap Admin"
    }
    bootstrap_res = client.post("/api/v1/auth/register", json=bootstrap_payload)
    assert bootstrap_res.status_code == status.HTTP_201_CREATED
    assert bootstrap_res.json()["role"] == "admin"

    # 1. Register new user (subsequent users get member role)
    reg_payload = {
        "email": "tester@test.com",
        "password": "strongpassword123",
        "full_name": "Test Engineer"
    }
    
    response = client.post("/api/v1/auth/register", json=reg_payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["email"] == "tester@test.com"
    assert "id" in data
    assert "role" in data
    assert data["role"] == "member"  # Subsequent role is member

    # 2. Prevent duplicate registrations
    dup_response = client.post("/api/v1/auth/register", json=reg_payload)
    assert dup_response.status_code == status.HTTP_400_BAD_REQUEST
    assert "already exists" in dup_response.json()["detail"].lower()

    # 3. Log in with correct credentials
    login_payload = {
        "email": "tester@test.com",
        "password": "strongpassword123"
    }
    login_response = client.post("/api/v1/auth/login", json=login_payload)
    assert login_response.status_code == status.HTTP_200_OK
    tokens = login_response.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"

    # 4. Access protected profile route
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    profile_response = client.get("/api/v1/auth/me", headers=headers)
    assert profile_response.status_code == status.HTTP_200_OK
    profile = profile_response.json()
    assert profile["email"] == "tester@test.com"
    assert profile["full_name"] == "Test Engineer"

    # 5. Access without headers
    unauthorized_response = client.get("/api/v1/auth/me")
    assert unauthorized_response.status_code == status.HTTP_403_FORBIDDEN
