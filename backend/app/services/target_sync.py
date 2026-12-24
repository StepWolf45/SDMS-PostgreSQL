from secrets import token_hex

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import (
    ColumnPolicy,
    DataRole,
    RegisteredTable,
    RowPolicy,
    SensitivityType,
    TableAccess,
    TableColumn,
    User,
)


def upsert(connection, model, rows: list[dict], key: str = "id") -> None:
    if not rows:
        return
    statement = insert(model.__table__).values(rows)
    updates = {
        column.name: getattr(statement.excluded, column.name)
        for column in model.__table__.columns
        if column.name != key
    }
    connection.execute(
        statement.on_conflict_do_update(index_elements=[key], set_=updates)
    )


def sync_target_metadata(
    session: Session, registered: RegisteredTable, target_engine: Engine
) -> None:
    users = session.scalars(select(User)).all()
    roles = session.scalars(select(DataRole)).all()
    types = session.scalars(select(SensitivityType)).all()
    columns = session.scalars(
        select(TableColumn).where(TableColumn.table_id == registered.id)
    ).all()
    table_access = session.scalars(
        select(TableAccess).where(TableAccess.table_id == registered.id)
    ).all()
    column_policies = session.scalars(
        select(ColumnPolicy).where(ColumnPolicy.table_id == registered.id)
    ).all()
    row_policies = session.scalars(
        select(RowPolicy).where(RowPolicy.table_id == registered.id)
    ).all()
    with target_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO sdms.context_keys (id, secret) VALUES (1, :secret) "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"secret": token_hex(32)},
        )
        upsert(
            connection,
            DataRole,
            [
                {
                    "id": role.id,
                    "name": role.name,
                    "description": role.description,
                    "created_at": role.created_at,
                    "updated_at": role.updated_at,
                }
                for role in roles
            ],
        )
        upsert(
            connection,
            SensitivityType,
            [
                {
                    "code": item.code,
                    "name": item.name,
                    "description": item.description,
                    "default_level": item.default_level,
                    "default_mask_function": item.default_mask_function,
                    "default_mask_params": item.default_mask_params,
                }
                for item in types
            ],
            key="code",
        )
        upsert(
            connection,
            User,
            [
                {
                    "id": user.id,
                    "username": user.username,
                    "password_hash": "",
                    "full_name": user.full_name,
                    "system_role": user.system_role,
                    "data_role_id": user.data_role_id,
                    "is_active": user.is_active,
                    "last_login_at": user.last_login_at,
                    "created_at": user.created_at,
                    "updated_at": user.updated_at,
                }
                for user in users
            ],
        )
        connection.execute(
            text(
                "UPDATE sdms.registered_tables "
                "SET source_key = 'deleted:' || id::text "
                "WHERE status = 'DELETED' AND source_key = 'default'"
            )
        )
        upsert(
            connection,
            RegisteredTable,
            [
                {
                    "id": registered.id,
                    "schema_name": registered.schema_name,
                    "table_name": registered.table_name,
                    "display_name": registered.display_name,
                    "status": registered.status,
                    "view_schema": registered.view_schema,
                    "view_name": registered.view_name,
                    "schema_signature": registered.schema_signature,
                    "published_at": registered.published_at,
                    "last_error": registered.last_error,
                    "created_by": registered.created_by,
                    "source_key": registered.source_key if registered.status == "DELETED" else "default",
                    "created_at": registered.created_at,
                    "updated_at": registered.updated_at,
                }
            ],
        )
        upsert(
            connection,
            TableColumn,
            [
                {
                    "id": column.id,
                    "table_id": column.table_id,
                    "ordinal_position": column.ordinal_position,
                    "column_name": column.column_name,
                    "data_type": column.data_type,
                    "is_nullable": column.is_nullable,
                    "is_primary_key": column.is_primary_key,
                    "classification_status": column.classification_status,
                    "sensitivity_code": column.sensitivity_code,
                    "sensitivity_level": column.sensitivity_level,
                    "detection_confidence": column.detection_confidence,
                    "detection_reason": column.detection_reason,
                    "match_ratio": column.match_ratio,
                    "is_active": column.is_active,
                }
                for column in columns
            ],
        )
        for model in (TableAccess, ColumnPolicy, RowPolicy):
            connection.execute(delete(model).where(model.table_id == registered.id))
        upsert(
            connection,
            TableAccess,
            [
                {
                    "id": item.id,
                    "table_id": item.table_id,
                    "role_id": item.role_id,
                    "user_id": item.user_id,
                    "allowed": item.allowed,
                }
                for item in table_access
            ],
        )
        upsert(
            connection,
            ColumnPolicy,
            [
                {
                    "id": item.id,
                    "table_id": item.table_id,
                    "column_id": item.column_id,
                    "role_id": item.role_id,
                    "user_id": item.user_id,
                    "access_mode": item.access_mode,
                    "mask_function": item.mask_function,
                    "mask_params": item.mask_params,
                }
                for item in column_policies
            ],
        )
        upsert(
            connection,
            RowPolicy,
            [
                {
                    "id": item.id,
                    "table_id": item.table_id,
                    "column_id": item.column_id,
                    "role_id": item.role_id,
                    "user_id": item.user_id,
                    "operator": item.operator,
                    "value": item.value,
                }
                for item in row_policies
            ],
        )


def target_context_secret(target_engine: Engine) -> str:
    with target_engine.connect() as connection:
        secret = connection.scalar(
            text("SELECT secret FROM sdms.context_keys WHERE id = 1")
        )
    if not secret:
        raise RuntimeError("Ключ внешнего источника не инициализирован")
    return secret
