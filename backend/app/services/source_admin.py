from pathlib import Path
from secrets import token_hex
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.connections import active_source_key, build_url, reset_source_engines
from app.credentials import encrypt_value
from app.models import DataSourceConfig, RegisteredTable
from app.schemas import ConnectionRequest

ROOT = Path(__file__).resolve().parents[2]


class SourceConnectionError(Exception):
    pass


def temporary_engine(payload: ConnectionRequest) -> Engine:
    return create_engine(
        build_url(
            payload.admin_username,
            payload.admin_password,
            payload.host,
            payload.port,
            payload.database_name,
            payload.sslmode,
        ),
        pool_pre_ping=True,
    )


def test_source(payload: ConnectionRequest) -> str:
    engine = temporary_engine(payload)
    try:
        with engine.connect() as connection:
            version = connection.scalar(text("SELECT version()"))
            major = int(connection.scalar(text("SHOW server_version_num"))) // 10000
        if major < 15:
            raise SourceConnectionError("Требуется PostgreSQL версии 15 или новее")
        return version
    except SQLAlchemyError as exc:
        raise SourceConnectionError("Не удалось подключиться к PostgreSQL") from exc
    finally:
        engine.dispose()


def quoted_literal(connection, value: str) -> str:
    return connection.scalar(text("SELECT quote_literal(:value)"), {"value": value})


def run_target_migrations(payload: ConnectionRequest) -> None:
    database_url = build_url(
        payload.admin_username,
        payload.admin_password,
        payload.host,
        payload.port,
        payload.database_name,
        payload.sslmode,
    ).render_as_string(hide_password=False)
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")


def provision_source(payload: ConnectionRequest) -> str:
    version = test_source(payload)
    engine = temporary_engine(payload)
    try:
        with engine.begin() as connection:
            for role, login in (("sdms_runtime", True), ("sdms_view_owner", False)):
                exists = connection.scalar(
                    text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}
                )
                if not exists:
                    connection.execute(
                        text(
                            f"CREATE ROLE {role} {'LOGIN' if login else 'NOLOGIN'} "
                            "NOSUPERUSER NOINHERIT NOBYPASSRLS"
                        )
                    )
            connection.execute(
                text(
                    "ALTER ROLE sdms_runtime WITH LOGIN PASSWORD "
                    + quoted_literal(connection, payload.runtime_password)
                    + " NOSUPERUSER NOINHERIT NOBYPASSRLS"
                )
            )
            database = engine.dialect.identifier_preparer.quote(payload.database_name)
            connection.execute(
                text(f"GRANT CONNECT ON DATABASE {database} TO sdms_runtime, sdms_view_owner")
            )
        run_target_migrations(payload)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO sdms.context_keys (id, secret) VALUES (1, :secret) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"secret": token_hex(32)},
            )
        return version
    except SQLAlchemyError as exc:
        raise SourceConnectionError(
            "Подключение успешно, но подготовить базу не удалось. Проверьте права на создание ролей, схем и расширений."
        ) from exc
    finally:
        engine.dispose()


def deactivate_current_source(session: Session) -> None:
    from app.services.policies import unpublish_table

    source_key = active_source_key(session)
    published = session.scalars(
        select(RegisteredTable).where(
            RegisteredTable.source_key == source_key,
            RegisteredTable.status == "PUBLISHED",
        )
    ).all()
    for registered in published:
        unpublish_table(session, registered)
    if source_key == "external":
        tables = session.scalars(
            select(RegisteredTable).where(RegisteredTable.source_key == "external")
        ).all()
        for registered in tables:
            registered.source_key = "archived"
            registered.view_name = f"archived_{registered.id}_{uuid4().hex[:24]}"


def connect_source(session: Session, payload: ConnectionRequest) -> DataSourceConfig:
    provision_source(payload)
    deactivate_current_source(session)
    admin_password = encrypt_value(session, payload.admin_password)
    runtime_password = encrypt_value(session, payload.runtime_password)
    config = session.get(DataSourceConfig, 1)
    if config is None:
        config = DataSourceConfig(id=1)
        session.add(config)
    config.name = payload.name.strip()
    config.host = payload.host.strip()
    config.port = payload.port
    config.database_name = payload.database_name
    config.admin_username = payload.admin_username
    config.admin_password_encrypted = admin_password
    config.runtime_username = "sdms_runtime"
    config.runtime_password_encrypted = runtime_password
    config.sslmode = payload.sslmode
    config.status = "READY"
    config.last_error = None
    reset_source_engines()
    session.flush()
    return config


def disconnect_source(session: Session) -> None:
    if active_source_key(session) == "external":
        deactivate_current_source(session)
    config = session.get(DataSourceConfig, 1)
    if config:
        session.delete(config)
    reset_source_engines()
