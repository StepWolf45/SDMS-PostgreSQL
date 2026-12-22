import hashlib
import hmac
from secrets import token_hex
from typing import Any

from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.database import engine, runtime_engine
from app.models import ContextKey, RegisteredTable, TableAccess, TableColumn, User, utcnow
from app.services.catalog import read_columns, schema_signature

MASK_FUNCTIONS = {
    "FULL",
    "PARTIAL",
    "EMAIL",
    "PHONE",
    "CARD",
    "DATE_YEAR",
    "DATE_SHIFT",
    "NULL",
    "NUMERIC_NOISE",
    "HASH",
    "PSEUDONYM",
}


class PolicyError(Exception):
    pass


def quoted(identifier: str) -> str:
    return engine.dialect.identifier_preparer.quote(identifier)


def qualified(schema: str, name: str) -> str:
    return f"{quoted(schema)}.{quoted(name)}"


def has_table_access(
    session: Session, registered: RegisteredTable, user: User, published_only: bool = True
) -> bool:
    if not user.is_active or (published_only and registered.status != "PUBLISHED"):
        return False
    override = session.scalar(
        select(TableAccess).where(
            TableAccess.table_id == registered.id,
            TableAccess.user_id == user.id,
        )
    )
    if override is not None:
        return override.allowed
    if user.data_role_id is not None:
        role_access = session.scalar(
            select(TableAccess).where(
                TableAccess.table_id == registered.id,
                TableAccess.role_id == user.data_role_id,
            )
        )
        return role_access.allowed if role_access is not None else False
    return False


def validate_publication(session: Session, registered: RegisteredTable) -> list[TableColumn]:
    columns = list(
        session.scalars(
            select(TableColumn).where(
                TableColumn.table_id == registered.id,
                TableColumn.is_active.is_(True),
            )
        ).all()
    )
    if not columns:
        raise PolicyError("В таблице нет доступных столбцов")
    unreviewed = [column.column_name for column in columns if column.classification_status == "UNREVIEWED"]
    if unreviewed:
        raise PolicyError("Необходимо проверить классификацию всех столбцов")
    if any(column.classification_status == "CONFIRMED" and not column.sensitivity_code for column in columns):
        raise PolicyError("Для чувствительного столбца не указана категория")
    current_signature = schema_signature(read_columns(registered.schema_name, registered.table_name))
    if current_signature != registered.schema_signature:
        raise PolicyError("Схема таблицы изменилась; повторите сканирование")
    return columns


def publish_table(session: Session, registered: RegisteredTable) -> None:
    columns = validate_publication(session, registered)
    connection = session.connection()
    source = qualified(registered.schema_name, registered.table_name)
    view = qualified(registered.view_schema, registered.view_name)
    for role in ("sdms_runtime", "sdms_view_owner"):
        if not connection.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}):
            raise PolicyError(f"Системная роль {role} не создана")
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS sdms_secure"))
    connection.execute(text("REVOKE ALL ON SCHEMA sdms_secure FROM PUBLIC"))
    connection.execute(text("GRANT USAGE ON SCHEMA sdms TO sdms_runtime, sdms_view_owner"))
    connection.execute(text("GRANT USAGE ON SCHEMA sdms_secure TO sdms_runtime"))
    for function in (
        "sdms.current_user_id()",
        "sdms.mask_text(text, text, jsonb)",
        "sdms.mask_column(bigint, text)",
        "sdms.table_allowed(bigint)",
        "sdms.row_matches_policies(bigint, jsonb)",
        "sdms.row_allowed(bigint, jsonb)",
    ):
        connection.execute(text(f"GRANT EXECUTE ON FUNCTION {function} TO sdms_runtime, sdms_view_owner"))
    connection.execute(text(f"GRANT USAGE ON SCHEMA {quoted(registered.schema_name)} TO sdms_view_owner"))
    connection.execute(text(f"GRANT SELECT ON {source} TO sdms_view_owner"))
    connection.execute(text(f"REVOKE ALL ON {source} FROM sdms_runtime"))
    connection.execute(text(f"ALTER TABLE {source} ENABLE ROW LEVEL SECURITY"))
    connection.execute(text(f"ALTER TABLE {source} FORCE ROW LEVEL SECURITY"))
    connection.execute(text(f"DROP POLICY IF EXISTS sdms_access ON {source}"))
    connection.execute(
        text(
            f"CREATE POLICY sdms_access ON {source} FOR SELECT TO sdms_view_owner "
            f"USING (sdms.row_allowed({registered.id}, to_jsonb({quoted(registered.table_name)})))"
        )
    )
    expressions = []
    for column in sorted(columns, key=lambda item: item.ordinal_position):
        name = quoted(column.column_name)
        if column.sensitivity_code:
            expressions.append(f"sdms.mask_column({column.id}, {name}::text) AS {name}")
        else:
            expressions.append(name)
    connection.execute(text(f"DROP VIEW IF EXISTS {view}"))
    connection.execute(
        text(f"CREATE VIEW {view} AS SELECT {', '.join(expressions)} FROM {source}")
    )
    connection.execute(text(f"ALTER VIEW {view} OWNER TO sdms_view_owner"))
    connection.execute(text(f"REVOKE ALL ON {view} FROM PUBLIC"))
    connection.execute(text(f"GRANT SELECT ON {view} TO sdms_runtime"))
    registered.status = "PUBLISHED"
    registered.published_at = utcnow()
    registered.last_error = None


def unpublish_table(registered: RegisteredTable) -> None:
    with engine.begin() as connection:
        view = qualified(registered.view_schema, registered.view_name)
        connection.execute(text(f"REVOKE SELECT ON {view} FROM sdms_runtime"))
    registered.status = "CONFIGURED"
    registered.published_at = None


def apply_user_context(
    connection: Connection, session: Session, user_id: int
) -> None:
    key = session.get(ContextKey, 1)
    if key is None:
        raise PolicyError("Ключ контекста пользователя не инициализирован")
    nonce = token_hex(16)
    signature = hmac.new(
        key.secret.encode("utf-8"), f"{user_id}:{nonce}".encode("utf-8"), hashlib.sha256
    ).hexdigest()
    connection.execute(
        text(
            "SELECT set_config('sdms.current_user_id', :user_id, true), "
            "set_config('sdms.context_nonce', :nonce, true), "
            "set_config('sdms.context_signature', :signature, true)"
        ),
        {"user_id": str(user_id), "nonce": nonce, "signature": signature},
    )


def read_published_rows(
    session: Session, registered: RegisteredTable, user: User, page: int, page_size: int
) -> dict[str, Any]:
    offset = (page - 1) * page_size
    view = qualified(registered.view_schema, registered.view_name)
    with runtime_engine.begin() as connection:
        apply_user_context(connection, session, user.id)
        total = connection.scalar(text(f"SELECT count(*) FROM {view}")) or 0
        rows = connection.execute(
            text(f"SELECT * FROM {view} ORDER BY 1 LIMIT :limit OFFSET :offset"),
            {"limit": page_size, "offset": offset},
        ).mappings().all()
    return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


def preview_rows(
    session: Session,
    registered: RegisteredTable,
    target_user: User,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    if not has_table_access(session, registered, target_user, published_only=False):
        raise PolicyError("У выбранного пользователя нет доступа к таблице")
    columns = list(
        session.scalars(
            select(TableColumn)
            .where(TableColumn.table_id == registered.id, TableColumn.is_active.is_(True))
            .order_by(TableColumn.ordinal_position)
        ).all()
    )
    source = qualified(registered.schema_name, registered.table_name)
    expressions = []
    for column in columns:
        name = quoted(column.column_name)
        if column.sensitivity_code:
            expressions.append(f"sdms.mask_column({column.id}, {name}::text) AS {name}")
        else:
            expressions.append(name)
    predicate = f"sdms.row_matches_policies({registered.id}, to_jsonb(sdms_source))"
    offset = (page - 1) * page_size
    with engine.begin() as connection:
        apply_user_context(connection, session, target_user.id)
        total = connection.scalar(text(f"SELECT count(*) FROM {source} AS sdms_source WHERE {predicate}")) or 0
        rows = connection.execute(
            text(
                f"SELECT {', '.join(expressions)} FROM {source} AS sdms_source WHERE {predicate} "
                "ORDER BY 1 LIMIT :limit OFFSET :offset"
            ),
            {"limit": page_size, "offset": offset},
        ).mappings().all()
    return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}
