from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError


def login(client, username, password):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_complete_security_workflow(client, database_url):
    login(client, "operator", "Demo123!")
    assert client.get("/api/data/tables").json() == []

    admin = login(client, "admin", "Admin123!")
    headers = {"X-CSRF-Token": admin["csrf_token"]}
    users = client.get("/api/admin/users").json()["items"]
    operator = next(user for user in users if user["username"] == "operator")
    analyst = next(user for user in users if user["username"] == "analyst")

    registered = client.post(
        "/api/catalog/tables",
        headers=headers,
        json={"schema_name": "demo", "table_name": "patients", "display_name": "Пациенты"},
    )
    assert registered.status_code == 201, registered.text
    table_id = registered.json()["id"]
    scan = client.post(f"/api/catalog/tables/{table_id}/scan", headers=headers)
    assert scan.status_code == 200, scan.text
    assert scan.json()["status"] == "COMPLETED"
    detail = client.get(f"/api/catalog/tables/{table_id}").json()
    columns = detail["columns"]
    detected = {column["column_name"]: column["sensitivity_code"] for column in columns}
    assert detected["email"] == "PII"
    assert detected["card_number"] == "FIN"
    assert detected["diagnosis"] == "PHI"
    assert detected["password_hash"] == "AUTH"
    assert detected["department"] is None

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
    assert review.json()["table"]["status"] == "CONFIGURED"

    by_name = {column["column_name"]: column for column in columns}
    column_policies = []

    def policy(column, role_id=None, user_id=None, mode="MASK", function=None, params=None):
        column_policies.append(
            {
                "column_id": by_name[column]["id"],
                "role_id": role_id,
                "user_id": user_id,
                "access_mode": mode,
                "mask_function": function,
                "mask_params": params or {},
            }
        )

    policy("full_name", role_id=operator["data_role_id"], function="PARTIAL", params={"keep_start": 1, "keep_end": 0})
    policy("email", role_id=operator["data_role_id"], function="EMAIL")
    policy("email", user_id=operator["id"], mode="ORIGINAL")
    policy("card_number", role_id=operator["data_role_id"], function="CARD")
    policy("diagnosis", role_id=operator["data_role_id"], mode="HIDE")
    policy("full_name", role_id=analyst["data_role_id"], mode="HIDE")
    policy("full_name", user_id=analyst["id"], function="PSEUDONYM")
    policy("diagnosis", role_id=analyst["data_role_id"], mode="ORIGINAL")
    payload = {
        "table_access": [
            {"role_id": operator["data_role_id"], "user_id": None, "allowed": True},
            {"role_id": analyst["data_role_id"], "user_id": None, "allowed": True},
        ],
        "column_policies": column_policies,
        "row_policies": [
            {"column_id": by_name["department"]["id"], "role_id": operator["data_role_id"], "user_id": None, "operator": "EQ", "value": "Терапия"},
            {"column_id": None, "role_id": analyst["data_role_id"], "user_id": None, "operator": "ALL", "value": None},
            {"column_id": by_name["department"]["id"], "role_id": None, "user_id": analyst["id"], "operator": "EQ", "value": "Кардиология"},
        ],
    }
    saved = client.put(f"/api/policies/tables/{table_id}", headers=headers, json=payload)
    assert saved.status_code == 200, saved.text

    operator_preview = client.get(
        f"/api/policies/tables/{table_id}/preview",
        params={"user_id": operator["id"], "page_size": 10},
    )
    assert operator_preview.status_code == 200, operator_preview.text
    assert operator_preview.json()["total"] == 4
    assert operator_preview.json()["items"][0]["email"] == "ivanov@example.test"
    assert operator_preview.json()["items"][0]["diagnosis"] is None
    analyst_preview = client.get(
        f"/api/policies/tables/{table_id}/preview",
        params={"user_id": analyst["id"], "page_size": 10},
    )
    assert analyst_preview.json()["total"] == 2
    assert analyst_preview.json()["items"][0]["full_name"].startswith("ref_")
    assert "гипертензия" in analyst_preview.json()["items"][0]["diagnosis"].lower()

    published = client.post(f"/api/policies/tables/{table_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "PUBLISHED"
    view_name = published.json()["view_name"]
    assert view_name == "demo__patients"

    login(client, "operator", "Demo123!")
    available = client.get("/api/data/tables").json()
    assert len(available) == 1
    operator_rows = client.get(f"/api/data/tables/{table_id}/rows", params={"page_size": 10})
    assert operator_rows.status_code == 200, operator_rows.text
    assert operator_rows.json()["total"] == 4
    assert operator_rows.json()["items"][0]["email"] == "ivanov@example.test"
    assert operator_rows.json()["items"][0]["card_number"].startswith("****")
    assert operator_rows.json()["items"][0]["diagnosis"] is None

    login(client, "analyst", "Demo123!")
    analyst_rows = client.get(f"/api/data/tables/{table_id}/rows", params={"page_size": 10})
    assert analyst_rows.json()["total"] == 2
    assert analyst_rows.json()["items"][0]["full_name"].startswith("ref_")

    from app.database import SessionLocal, engine, runtime_engine
    from app.services.policies import apply_user_context

    with SessionLocal() as metadata, runtime_engine.begin() as connection:
        assert connection.scalar(text(f"SELECT count(*) FROM sdms_secure.{view_name}")) == 0
        apply_user_context(connection, metadata, operator["id"])
        assert connection.scalar(text(f"SELECT count(*) FROM sdms_secure.{view_name}")) == 4
        try:
            connection.execute(text("SELECT count(*) FROM demo.patients"))
        except ProgrammingError:
            pass
        else:
            raise AssertionError("Runtime role bypassed the secure view")

    admin = login(client, "admin", "Admin123!")
    headers = {"X-CSRF-Token": admin["csrf_token"]}
    audit = client.get(
        "/api/audit", params={"table_id": table_id, "action": "DATA_READ", "category": "PII"}
    )
    assert audit.status_code == 200, audit.text
    assert audit.json()["total"] == 2
    assert {event["username"] for event in audit.json()["items"]} == {"operator", "analyst"}

    from app.models import AuditEvent

    with SessionLocal.begin() as session:
        session.add(
            AuditEvent(
                occurred_at=datetime.now(UTC) - timedelta(days=120),
                username="legacy",
                action="DATA_READ",
                outcome="SUCCESS",
                details={},
                request_id=str(uuid4()),
            )
        )
    archived = client.post("/api/audit/archive", headers=headers)
    assert archived.status_code == 200, archived.text
    assert archived.json()["archived"] >= 1
    assert client.get("/api/audit", params={"username": "legacy"}).json()["total"] == 0
    assert client.get("/api/audit", params={"username": "legacy", "include_archived": True}).json()["total"] == 1

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE demo.patients ADD COLUMN late_note text"))
    changed = client.post(f"/api/catalog/tables/{table_id}/scan", headers=headers)
    assert changed.status_code == 200, changed.text
    assert client.get(f"/api/catalog/tables/{table_id}").json()["table"]["status"] == "SCANNED"
    login(client, "operator", "Demo123!")
    assert client.get("/api/data/tables").json() == []
    with runtime_engine.begin() as connection:
        try:
            connection.execute(text(f"SELECT count(*) FROM sdms_secure.{view_name}"))
        except ProgrammingError:
            pass
        else:
            raise AssertionError("Unpublished view remained accessible")

    admin = login(client, "admin", "Admin123!")
    headers = {"X-CSRF-Token": admin["csrf_token"]}
    detail = client.get(f"/api/catalog/tables/{table_id}").json()
    decisions = [
        {
            "column_id": column["id"],
            "classification_status": column["classification_status"] if column["column_name"] != "late_note" else "NOT_SENSITIVE",
            "sensitivity_code": column["sensitivity_code"] if column["column_name"] != "late_note" else None,
            "sensitivity_level": column["sensitivity_level"] if column["column_name"] != "late_note" else 0,
        }
        for column in detail["columns"]
    ]
    assert client.post(
        f"/api/catalog/tables/{table_id}/review", headers=headers, json={"decisions": decisions}
    ).status_code == 200
    assert client.post(f"/api/policies/tables/{table_id}/publish", headers=headers).status_code == 200
    deleted = client.delete(f"/api/catalog/tables/{table_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text
    assert client.get("/api/catalog/tables").json() == []
    login(client, "operator", "Demo123!")
    assert client.get("/api/data/tables").json() == []

    admin = login(client, "admin", "Admin123!")
    headers = {"X-CSRF-Token": admin["csrf_token"]}
    deletion_audit = client.get(
        "/api/audit", params={"table_id": table_id, "action": "TABLE_DELETE"}
    )
    assert deletion_audit.status_code == 200
    assert deletion_audit.json()["total"] == 1
    assert deletion_audit.json()["items"][0]["table_name"] == "Пациенты"
    with engine.connect() as connection:
        rls_state = connection.execute(
            text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = 'demo.patients'::regclass")
        ).one()
    assert rls_state == (False, False)
    registered_again = client.post(
        "/api/catalog/tables",
        headers=headers,
        json={"schema_name": "demo", "table_name": "patients", "display_name": "Пациенты повторно"},
    )
    assert registered_again.status_code == 201, registered_again.text
    assert registered_again.json()["id"] != table_id
    assert registered_again.json()["view_name"] == "demo__patients"

    new_table_id = registered_again.json()["id"]
    assert client.post(f"/api/catalog/tables/{new_table_id}/scan", headers=headers).status_code == 200
    detail = client.get(f"/api/catalog/tables/{new_table_id}").json()
    columns = detail["columns"]
    decisions = [
        {
            "column_id": column["id"],
            "classification_status": "CONFIRMED" if column["column_name"] != "department" and column["sensitivity_code"] else "NOT_SENSITIVE",
            "sensitivity_code": column["sensitivity_code"] if column["column_name"] != "department" else None,
            "sensitivity_level": column["sensitivity_level"] if column["column_name"] != "department" and column["sensitivity_code"] else 0,
        }
        for column in columns
    ]
    assert client.post(
        f"/api/catalog/tables/{new_table_id}/review", headers=headers, json={"decisions": decisions}
    ).status_code == 200
    by_name = {column["column_name"]: column for column in columns}
    payload = {
        "table_access": [{"role_id": operator["data_role_id"], "user_id": None, "allowed": True}],
        "column_policies": [{
            "column_id": by_name["email"]["id"],
            "role_id": operator["data_role_id"],
            "user_id": None,
            "access_mode": "MASK",
            "mask_function": "EMAIL",
            "mask_params": {},
        }],
        "row_policies": [{"column_id": None, "role_id": operator["data_role_id"], "user_id": None, "operator": "ALL", "value": None}],
    }
    assert client.put(f"/api/policies/tables/{new_table_id}", headers=headers, json=payload).status_code == 200
    decisions = [
        {
            **decision,
            "classification_status": "NOT_SENSITIVE" if decision["column_id"] == by_name["email"]["id"] else decision["classification_status"],
            "sensitivity_code": None if decision["column_id"] == by_name["email"]["id"] else decision["sensitivity_code"],
            "sensitivity_level": 0 if decision["column_id"] == by_name["email"]["id"] else decision["sensitivity_level"],
        }
        for decision in decisions
    ]
    assert client.post(
        f"/api/catalog/tables/{new_table_id}/review", headers=headers, json={"decisions": decisions}
    ).status_code == 200
    from app.models import ColumnPolicy

    with SessionLocal() as session:
        assert session.query(ColumnPolicy).filter_by(table_id=new_table_id).count() == 0
    assert client.get(f"/api/policies/tables/{new_table_id}").json()["column_policies"] == []
    payload["column_policies"] = []
    assert client.put(f"/api/policies/tables/{new_table_id}", headers=headers, json=payload).status_code == 200
