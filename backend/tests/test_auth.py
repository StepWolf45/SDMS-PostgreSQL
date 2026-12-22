def login(client, username="admin", password="Admin123!"):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_authentication_csrf_and_logout(client):
    assert client.get("/api/auth/me").status_code == 401
    failed = client.post(
        "/api/auth/login", json={"username": "admin", "password": "incorrect"}
    )
    assert failed.status_code == 401
    auth = login(client)
    assert auth["user"]["system_role"] == "ADMIN"
    assert client.get("/api/admin/users").status_code == 200
    current = client.get("/api/auth/me")
    assert current.status_code == 200
    csrf = current.json()["csrf_token"]
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_regular_user_cannot_access_admin_api(client):
    login(client, "operator", "Demo123!")
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/audit").status_code == 403
