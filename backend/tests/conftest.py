import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
ADMIN_URL = os.getenv(
    "SDMS_TEST_ADMIN_URL", "postgresql://sdms_admin@localhost:55432/postgres"
)


@pytest.fixture(scope="session")
def database_url():
    name = f"sdms_test_{uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    from sqlalchemy import URL, make_url

    admin = make_url(ADMIN_URL)
    app_url = URL.create(
        "postgresql+psycopg",
        username=admin.username,
        password=admin.password,
        host=admin.host,
        port=admin.port,
        database=name,
        query=dict(admin.query),
    ).render_as_string(hide_password=False)
    runtime_url = URL.create(
        "postgresql+psycopg",
        username="sdms_runtime",
        password=os.getenv("SDMS_TEST_RUNTIME_PASSWORD", "sdms_runtime"),
        host=admin.host,
        port=admin.port,
        database=name,
        query=dict(admin.query),
    ).render_as_string(hide_password=False)
    os.environ["SDMS_DATABASE_URL"] = app_url
    os.environ["SDMS_RUNTIME_DATABASE_URL"] = runtime_url
    os.environ["SDMS_BOOTSTRAP_ADMIN_PASSWORD"] = "Admin123!"
    os.environ["SDMS_DEMO_USER_PASSWORD"] = "Demo123!"
    os.environ["SDMS_COOKIE_SECURE"] = "false"
    with psycopg.connect(app_url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as connection:
        connection.execute((ROOT / "db" / "demo.sql").read_text(encoding="utf-8"))
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    command.upgrade(config, "head")
    yield {"app": app_url, "runtime": runtime_url, "name": name}
    from app.database import engine, runtime_engine

    engine.dispose()
    runtime_engine.dispose()
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
        )


@pytest.fixture(scope="session")
def client(database_url):
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
