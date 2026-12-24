from pathlib import Path
from secrets import token_urlsafe

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.connections import get_source_engines
from app.models import RegisteredTable, User

ROOT = Path(__file__).resolve().parents[2]
FUNCTION_GRANTS = (
    "sdms.current_user_id()",
    "sdms.mask_text(text, text, jsonb)",
    "sdms.mask_column(bigint, text)",
    "sdms.table_allowed(bigint)",
    "sdms.row_matches_policies(bigint, jsonb)",
    "sdms.row_allowed(bigint, jsonb)",
)


def direct_role_name(user: User) -> str:
    return f"sdms_u_{user.id}"


def quoted(connection: Connection, identifier: str) -> str:
    return connection.dialect.identifier_preparer.quote(identifier)


def quoted_literal(connection: Connection, value: str) -> str:
    return connection.scalar(text("SELECT quote_literal(:value)"), {"value": value})


def qualified_view(connection: Connection, registered: RegisteredTable) -> str:
    return f"{quoted(connection, registered.view_schema)}.{quoted(connection, registered.view_name)}"


def published_tables(session: Session) -> list[RegisteredTable]:
    source_key = get_source_engines(session).source_key
    return list(
        session.scalars(
            select(RegisteredTable).where(
                RegisteredTable.source_key == source_key,
                RegisteredTable.status == "PUBLISHED",
            )
        ).all()
    )


def lockdown_source_schema(session: Session, connection: Connection, schema_name: str) -> None:
    sources = get_source_engines(session)
    schema = quoted(connection, schema_name)
    connection.execute(text(f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC"))
    connection.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO sdms_runtime, sdms_view_owner"))
    admin = quoted(connection, sources.admin.url.username)
    connection.execute(text(f"GRANT USAGE, CREATE ON SCHEMA {schema} TO {admin}"))


def ensure_role(connection: Connection, user: User, reset_password: bool = False) -> str | None:
    role_name = direct_role_name(user)
    role = quoted(connection, role_name)
    exists = connection.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role_name})
    password = token_urlsafe(24) if reset_password or not exists else None
    if not exists:
        connection.execute(
            text(f"CREATE ROLE {role} LOGIN PASSWORD {quoted_literal(connection, password)}")
        )
    if password:
        connection.execute(text(f"ALTER ROLE {role} WITH LOGIN PASSWORD {quoted_literal(connection, password)}"))
    connection.execute(text(f"ALTER ROLE {role} NOSUPERUSER NOINHERIT NOBYPASSRLS"))
    connection.execute(text(f"ALTER ROLE {role} SET search_path = sdms_secure, public"))
    database = quoted(connection, connection.scalar(text("SELECT current_database()")))
    connection.execute(text(f"GRANT CONNECT ON DATABASE {database} TO {role}"))
    connection.execute(text(f"GRANT USAGE ON SCHEMA sdms, sdms_secure TO {role}"))
    for function in FUNCTION_GRANTS:
        connection.execute(text(f"GRANT EXECUTE ON FUNCTION {function} TO {role}"))
    return password


def grant_view_access(session: Session, connection: Connection, registered: RegisteredTable) -> None:
    lockdown_source_schema(session, connection, registered.schema_name)
    view = qualified_view(connection, registered)
    users = session.scalars(
        select(User).where(User.system_role == "USER", User.is_active.is_(True))
    ).all()
    for user in users:
        ensure_role(connection, user)
        connection.execute(text(f"GRANT SELECT ON {view} TO {quoted(connection, direct_role_name(user))}"))


def provision_direct_user(session: Session, user: User, reset_password: bool = False) -> dict:
    sources = get_source_engines(session)
    with sources.admin.begin() as connection:
        password = ensure_role(connection, user, reset_password)
        lockdown_source_schema(session, connection, "public")
        views = published_tables(session)
        for registered in views:
            lockdown_source_schema(session, connection, registered.schema_name)
            connection.execute(
                text(
                    f"GRANT SELECT ON {qualified_view(connection, registered)} "
                    f"TO {quoted(connection, direct_role_name(user))}"
                )
            )
    return {
        "role_name": direct_role_name(user),
        "password": password,
        "database_name": sources.admin.url.database,
        "views": [
            {
                "schema_name": registered.schema_name,
                "table_name": registered.table_name,
                "view_schema": registered.view_schema,
                "view_name": registered.view_name,
            }
            for registered in views
        ],
    }


def direct_access_guide(session: Session, user: User) -> dict:
    from app.services.policies import has_table_access

    sources = get_source_engines(session)
    views = [
        {
            "schema_name": registered.schema_name,
            "table_name": registered.table_name,
            "view_schema": registered.view_schema,
            "view_name": registered.view_name,
        }
        for registered in published_tables(session)
        if has_table_access(session, registered, user)
    ]
    return {
        "role_name": direct_role_name(user),
        "database_name": sources.admin.url.database,
        "views": views,
    }


def sync_published_metadata(session: Session) -> None:
    from app.services.target_sync import sync_target_metadata

    sources = get_source_engines(session)
    if sources.source_key == "default":
        return
    for registered in published_tables(session):
        sync_target_metadata(session, registered, sources.admin)


def provision_all_users(session: Session) -> None:
    sources = get_source_engines(session)
    users = session.scalars(
        select(User).where(User.system_role == "USER", User.is_active.is_(True))
    ).all()
    with sources.admin.begin() as connection:
        lockdown_source_schema(session, connection, "public")
        for user in users:
            ensure_role(connection, user)
        for registered in published_tables(session):
            grant_view_access(session, connection, registered)
    sync_published_metadata(session)


def set_direct_user_access(session: Session, user: User) -> None:
    if user.system_role != "USER":
        sync_published_metadata(session)
        return
    if user.is_active:
        provision_direct_user(session, user)
    else:
        sources = get_source_engines(session)
        with sources.admin.begin() as connection:
            role = quoted(connection, direct_role_name(user))
            connection.execute(text(f"ALTER ROLE {role} NOLOGIN"))
            for registered in published_tables(session):
                connection.execute(
                    text(f"REVOKE SELECT ON {qualified_view(connection, registered)} FROM {role}")
                )
    sync_published_metadata(session)


def migrate_direct_source(session: Session) -> None:
    sources = get_source_engines(session)
    if sources.source_key == "default":
        return
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option(
        "sqlalchemy.url", sources.admin.url.render_as_string(hide_password=False)
    )
    command.upgrade(config, "head")
