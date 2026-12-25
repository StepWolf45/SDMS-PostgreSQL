from uuid import uuid4
import os

import psycopg
from psycopg import sql
from sqlalchemy import make_url

ADMIN_URL = os.getenv(
    "SDMS_TEST_ADMIN_URL", "postgresql://sdms_admin@localhost:55432/postgres"
)


def login(client, username="admin", password="Admin123!"):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_external_postgresql_connection(client, database_url):
    name = f"sdms_external_{uuid4().hex[:12]}"
    admin = make_url(ADMIN_URL)
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        external_url = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
        with psycopg.connect(external_url, autocommit=True) as connection:
            connection.execute("CREATE DOMAIN public.publication_year AS integer")
            connection.execute(
                """
                CREATE TABLE public.clients (
                    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    release_year public.publication_year,
                    full_name text,
                    email text,
                    card_number varchar(19),
                    diagnosis text,
                    department text,
                    owner_id integer
                )
                """
            )
            connection.execute(
                """
                INSERT INTO public.clients
                    (full_name, email, card_number, diagnosis, department, owner_id)
                VALUES
                    ('Тестов Иван', 'ivan@example.test', '4111111111111111', 'J06.9 Инфекция', 'Терапия', 2),
                    ('Смирнова Анна', 'anna@example.test', '5555555555554444', 'I10 Гипертензия', 'Кардиология', 3),
                    ('Петров Олег', 'oleg@example.test', '4242424242424242', 'E11.9 Диабет', 'Терапия', 2)
                """
            )
        payload = {
            "name": "Внешняя тестовая PostgreSQL",
            "host": admin.host,
            "port": admin.port,
            "database_name": name,
            "admin_username": admin.username,
            "admin_password": admin.password,
            "runtime_password": "sdms_runtime",
            "sslmode": "disable",
        }
        auth = login(client)
        headers = {"X-CSRF-Token": auth["csrf_token"]}
        tested = client.post("/api/admin/connection/test", headers=headers, json=payload)
        assert tested.status_code == 200, tested.text
        connected = client.put("/api/admin/connection", headers=headers, json=payload)
        assert connected.status_code == 200, connected.text
        assert "external_admin" not in connected.text
        assert "admin_password" not in connected.json()
        assert "runtime_password" not in connected.json()

        registered = client.post(
            "/api/catalog/tables",
            headers=headers,
            json={"schema_name": "public", "table_name": "clients", "display_name": "Внешние клиенты"},
        )
        assert registered.status_code == 201, registered.text
        table_id = registered.json()["id"]
        scan = client.post(f"/api/catalog/tables/{table_id}/scan", headers=headers)
        assert scan.status_code == 200, scan.text
        detail = client.get(f"/api/catalog/tables/{table_id}").json()
        columns = detail["columns"]
        assert {column["column_name"]: column["data_type"] for column in columns}["release_year"] == "publication_year"
        assert {column["column_name"]: column["sensitivity_code"] for column in columns}["email"] == "PII"
        decisions = []
        for column in columns:
            sensitive = column["column_name"] != "department" and bool(column["sensitivity_code"])
            decisions.append(
                {
                    "column_id": column["id"],
                    "classification_status": "CONFIRMED" if sensitive else "NOT_SENSITIVE",
                    "sensitivity_code": column["sensitivity_code"] if sensitive else None,
                    "sensitivity_level": column["sensitivity_level"] if sensitive else 0,
                }
            )
        review = client.post(
            f"/api/catalog/tables/{table_id}/review", headers=headers, json={"decisions": decisions}
        )
        assert review.status_code == 200, review.text

        users = client.get("/api/admin/users").json()["items"]
        operator = next(user for user in users if user["username"] == "operator")
        by_name = {column["column_name"]: column for column in columns}
        policies = {
            "table_access": [
                {"role_id": operator["data_role_id"], "user_id": None, "allowed": True}
            ],
            "column_policies": [
                {
                    "column_id": by_name["email"]["id"],
                    "role_id": None,
                    "user_id": operator["id"],
                    "access_mode": "ORIGINAL",
                    "mask_function": None,
                    "mask_params": {},
                },
                {
                    "column_id": by_name["card_number"]["id"],
                    "role_id": operator["data_role_id"],
                    "user_id": None,
                    "access_mode": "MASK",
                    "mask_function": "CARD",
                    "mask_params": {},
                },
            ],
            "row_policies": [
                {
                    "column_id": by_name["department"]["id"],
                    "role_id": operator["data_role_id"],
                    "user_id": None,
                    "operator": "EQ",
                    "value": "Терапия",
                }
            ],
        }
        saved = client.put(f"/api/policies/tables/{table_id}", headers=headers, json=policies)
        assert saved.status_code == 200, saved.text
        preview = client.get(
            f"/api/policies/tables/{table_id}/preview", params={"user_id": operator["id"]}
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["total"] == 2, preview.json()
        assert preview.json()["items"][0]["email"] == "ivan@example.test"
        published = client.post(f"/api/policies/tables/{table_id}/publish", headers=headers)
        assert published.status_code == 200, published.text
        assert published.json()["view_name"] == "public__clients"

        login(client, "operator", "Demo123!")
        rows = client.get(f"/api/data/tables/{table_id}/rows")
        assert rows.status_code == 200, rows.text
        assert rows.json()["total"] == 2
        assert rows.json()["items"][0]["card_number"].startswith("****")

        guide = client.get("/api/data/direct-access")
        assert guide.status_code == 200, guide.text
        assert guide.json()["role_name"] == f"sdms_u_{operator['id']}"
        assert "password" not in guide.json()
        assert any(view["view_name"] == published.json()["view_name"] for view in guide.json()["views"])

        admin_auth = login(client)
        direct_access = client.post(
            f"/api/admin/users/{operator['id']}/database-access",
            headers={"X-CSRF-Token": admin_auth["csrf_token"]},
        )
        assert direct_access.status_code == 200, direct_access.text
        credentials = direct_access.json()
        assert any(view["view_name"] == published.json()["view_name"] for view in credentials["views"])
        direct_url = make_url(external_url).set(
            username=credentials["role_name"], password=credentials["password"]
        )
        with psycopg.connect(direct_url.render_as_string(hide_password=False)) as connection:
            direct_row = connection.execute(
                sql.SQL(
                    "SELECT session_user, sdms.current_user_id(), email, card_number "
                    "FROM sdms_secure.{} ORDER BY id LIMIT 1"
                ).format(sql.Identifier(published.json()["view_name"]))
            ).fetchone()
        assert direct_row[0] == credentials["role_name"]
        assert direct_row[1] == operator["id"]
        assert direct_row[2] == "ivan@example.test"
        assert direct_row[3].startswith("****")
        with psycopg.connect(direct_url.render_as_string(hide_password=False)) as connection:
            assert not connection.execute("SELECT has_schema_privilege(session_user, 'public', 'USAGE')").fetchone()[0]
            assert connection.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'").fetchone()[0] == 0

        deleted = client.delete(
            f"/api/catalog/tables/{table_id}",
            headers={"X-CSRF-Token": admin_auth["csrf_token"]},
        )
        assert deleted.status_code == 204, deleted.text
        with psycopg.connect(external_url, autocommit=True) as connection:
            connection.execute(
                "UPDATE sdms.registered_tables SET source_key = 'default' WHERE id = %s",
                (table_id,),
            )
        admin_headers = {"X-CSRF-Token": admin_auth["csrf_token"]}
        re_registered = client.post(
            "/api/catalog/tables",
            headers=admin_headers,
            json={"schema_name": "public", "table_name": "clients", "display_name": "Внешние клиенты"},
        )
        assert re_registered.status_code == 201, re_registered.text
        deleted_again = client.delete(
            f"/api/catalog/tables/{re_registered.json()['id']}", headers=admin_headers
        )
        assert deleted_again.status_code == 204, deleted_again.text
        login(client, "operator", "Demo123!")
        assert client.get("/api/data/tables").json() == []

        admin_auth = login(client)
        disconnected = client.delete(
            "/api/admin/connection",
            headers={"X-CSRF-Token": admin_auth["csrf_token"]},
        )
        assert disconnected.status_code == 200, disconnected.text
        assert disconnected.json()["configured"] is False
    finally:
        from app.connections import reset_source_engines

        reset_source_engines()
        with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
