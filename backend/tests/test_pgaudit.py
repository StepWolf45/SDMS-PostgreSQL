import csv


def audit_row(database, username, relation, command="READ", occurred_at="2026-12-25 12:00:00+03"):
    row = [""] * 35
    row[0] = occurred_at
    row[1] = username
    row[2] = database
    row[3] = "100"
    row[4] = "127.0.0.1:5432"
    row[5] = "session-id"
    row[6] = "1"
    row[26] = "SESSION"
    row[29] = command
    row[30] = "SELECT"
    row[31] = "VIEW"
    row[32] = relation
    row[33] = "SELECT sensitive_value FROM secret_table"
    return row


def test_pgaudit_endpoint_filters_events(client, tmp_path):
    from app.config import get_settings
    from app.connections import get_source_engines
    from app.database import SessionLocal

    settings = get_settings()
    previous = settings.audit_log_dir
    settings.audit_log_dir = str(tmp_path)
    try:
        with SessionLocal() as session:
            database = get_source_engines(session).admin.url.database
        rows = [
            audit_row(database, "sdms_u_2", "sdms_secure.public__clients", occurred_at="2026-12-25 12:01:00+03"),
            audit_row(database, "sdms_u_2", "sdms_secure.public__clients", occurred_at="2026-12-25 12:02:00+03"),
            audit_row(database, "sdms_u_4", "sdms_secure.public__clients"),
            audit_row(database, "sdms_u_2", "public.clients"),
            audit_row("other_database", "sdms_u_2", "sdms_secure.public__clients"),
            audit_row(database, "sdms_u_2", "sdms_secure.public__clients", command="WRITE"),
        ]
        with (tmp_path / "audit.csv").open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerows(rows)
        login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin123!"})
        assert login.status_code == 200
        response = client.get("/api/audit/sql", params={"username": "sdms_u_2", "page_size": 1})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["configured"] is True
        assert data["total"] == 2
        assert len(data["items"]) == 1
        event = data["items"][0]
        assert event["occurred_at"] == "2026-12-25 12:02:00+03"
        assert event["username"] == "sdms_u_2"
        assert event["relation"] == "sdms_secure.public__clients"
        assert event["command"] == "SELECT"
        assert event["ip_address"] == "127.0.0.1:5432"
        assert "statement" not in event
        second_page = client.get("/api/audit/sql", params={"username": "sdms_u_2", "page": 2, "page_size": 1})
        assert second_page.status_code == 200
        assert second_page.json()["items"][0]["occurred_at"] == "2026-12-25 12:01:00+03"
    finally:
        settings.audit_log_dir = previous


def test_pgaudit_not_configured(client, tmp_path):
    from app.config import get_settings

    settings = get_settings()
    previous = settings.audit_log_dir
    settings.audit_log_dir = str(tmp_path / "missing")
    try:
        login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin123!"})
        assert login.status_code == 200
        response = client.get("/api/audit/sql")
        assert response.status_code == 200
        assert response.json()["configured"] is False
        assert response.json()["items"] == []
    finally:
        settings.audit_log_dir = previous
