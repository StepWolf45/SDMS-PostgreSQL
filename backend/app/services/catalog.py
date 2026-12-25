import json
from hashlib import sha256
from typing import Any

from sqlalchemy import MetaData, Table, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import active_source_key, get_source_engines
from app.database import engine
from app.models import DiscoveryScan, RegisteredTable, ScanFinding, TableColumn, User
from app.services.discovery import detect_column

EXCLUDED_SCHEMAS = {"information_schema", "sdms", "sdms_secure"}


class CatalogError(Exception):
    pass


def allowed_schema(schema: str) -> bool:
    return schema not in EXCLUDED_SCHEMAS and not schema.startswith("pg_")


def stable_view_name(schema: str, table: str) -> str:
    candidate = f"{schema}__{table}"
    if len(candidate.encode("utf-8")) <= 63:
        return candidate
    return f"sdms_{sha256(candidate.encode('utf-8')).hexdigest()[:24]}"


def list_source_tables(session: Session) -> list[dict[str, Any]]:
    inspector = inspect(get_source_engines(session).admin)
    registered = set(
        session.execute(
            select(RegisteredTable.schema_name, RegisteredTable.table_name).where(
                RegisteredTable.source_key == active_source_key(session)
            )
        ).all()
    )
    result: list[dict[str, Any]] = []
    for schema in sorted(inspector.get_schema_names()):
        if not allowed_schema(schema):
            continue
        for table in sorted(inspector.get_table_names(schema=schema)):
            result.append(
                {
                    "schema_name": schema,
                    "table_name": table,
                    "registered": (schema, table) in registered,
                }
            )
    return result


def read_columns(
    schema: str, table: str, source_engine: Engine | None = None
) -> list[dict[str, Any]]:
    source_engine = source_engine or engine
    inspector = inspect(source_engine)
    if not allowed_schema(schema) or table not in inspector.get_table_names(schema=schema):
        raise CatalogError("Исходная таблица не найдена")
    primary_key = set(inspector.get_pk_constraint(table, schema=schema).get("constrained_columns") or [])
    columns = []
    for column in inspector.get_columns(table, schema=schema):
        columns.append(
            {
                "name": column["name"],
                "data_type": column["type"].compile(dialect=source_engine.dialect),
                "nullable": bool(column["nullable"]),
                "primary_key": column["name"] in primary_key,
                "ordinal_position": len(columns) + 1,
            }
        )
    return columns


def schema_signature(columns: list[dict[str, Any]]) -> str:
    serialized = json.dumps(columns, ensure_ascii=False, sort_keys=True)
    return sha256(serialized.encode("utf-8")).hexdigest()


def sync_columns(
    session: Session, registered: RegisteredTable, columns: list[dict[str, Any]]
) -> list[TableColumn]:
    existing = {
        column.column_name: column
        for column in session.scalars(
            select(TableColumn).where(TableColumn.table_id == registered.id)
        ).all()
    }
    synchronized: list[TableColumn] = []
    active_names = set()
    for metadata in columns:
        name = metadata["name"]
        active_names.add(name)
        column = existing.get(name)
        if column is None:
            column = TableColumn(table_id=registered.id, column_name=name)
            session.add(column)
        column.ordinal_position = metadata["ordinal_position"]
        column.data_type = metadata["data_type"]
        column.is_nullable = metadata["nullable"]
        column.is_primary_key = metadata["primary_key"]
        column.is_active = True
        synchronized.append(column)
    for name, column in existing.items():
        if name not in active_names:
            column.is_active = False
    session.flush()
    return synchronized


def register_table(
    session: Session, user: User, schema: str, table: str, display_name: str | None
) -> RegisteredTable:
    sources = get_source_engines(session)
    columns = read_columns(schema, table, sources.admin)
    registered = RegisteredTable(
        schema_name=schema,
        table_name=table,
        display_name=(display_name or table).strip(),
        status="REGISTERED",
        source_key=sources.source_key,
        view_name=stable_view_name(schema, table),
        schema_signature=schema_signature(columns),
        created_by=user.id,
    )
    session.add(registered)
    session.flush()
    sync_columns(session, registered, columns)
    return registered


def scan_table(
    session: Session, registered: RegisteredTable, user: User
) -> DiscoveryScan:
    settings = get_settings()
    sources = get_source_engines(session)
    if sources.source_key != registered.source_key:
        raise CatalogError("Подключение источника таблицы не активно")
    was_published = registered.status == "PUBLISHED"
    scan = DiscoveryScan(
        table_id=registered.id,
        started_by=user.id,
        sample_size=settings.discovery_sample_size,
        status="RUNNING",
    )
    registered.status = "SCANNING"
    registered.last_error = None
    session.add(scan)
    session.commit()
    try:
        columns = read_columns(registered.schema_name, registered.table_name, sources.admin)
        signature = schema_signature(columns)
        synchronized = sync_columns(session, registered, columns)
        source = Table(
            registered.table_name,
            MetaData(),
            schema=registered.schema_name,
            autoload_with=sources.admin,
        )
        query = select(source)
        if source.primary_key.columns:
            query = query.order_by(*source.primary_key.columns)
        with sources.admin.connect() as connection:
            rows = connection.execute(query.limit(scan.sample_size)).mappings().all()
        for column in synchronized:
            findings = detect_column(
                column.column_name,
                [row[column.column_name] for row in rows],
                registered.table_name,
                column.data_type,
            )
            for finding in findings:
                session.add(
                    ScanFinding(
                        scan_id=scan.id,
                        column_id=column.id,
                        detector_code=finding.detector_code,
                        sensitivity_code=finding.sensitivity_code,
                        confidence=finding.confidence,
                        match_ratio=finding.match_ratio,
                        matched_rows=finding.matched_rows,
                        sample_rows=finding.sample_rows,
                        reason=finding.reason,
                        row_numbers=finding.row_numbers,
                    )
                )
            if column.classification_status == "UNREVIEWED":
                best = findings[0] if findings else None
                column.sensitivity_code = best.sensitivity_code if best else None
                column.sensitivity_level = best.level if best else 0
                column.detection_confidence = best.confidence if best else 0
                column.detection_reason = best.reason if best else "Признаки чувствительных данных не обнаружены"
                column.match_ratio = best.match_ratio if best else 0
        if was_published and registered.schema_signature != signature:
            from app.services.policies import unpublish_table

            unpublish_table(session, registered)
            registered.status = "SCANNED"
        elif was_published:
            registered.status = "PUBLISHED"
        else:
            registered.status = "SCANNED"
        registered.schema_signature = signature
        scan.status = "COMPLETED"
        from app.models import utcnow

        scan.finished_at = utcnow()
        session.commit()
        return scan
    except Exception as exc:
        session.rollback()
        failed_scan = session.get(DiscoveryScan, scan.id)
        failed_table = session.get(RegisteredTable, registered.id)
        if failed_scan:
            failed_scan.status = "FAILED"
            failed_scan.error = str(exc)[:2000]
            from app.models import utcnow

            failed_scan.finished_at = utcnow()
        if failed_table:
            if was_published:
                from app.services.policies import unpublish_table

                unpublish_table(session, failed_table)
            failed_table.status = "ERROR"
            failed_table.last_error = str(exc)[:2000]
        session.commit()
        raise CatalogError("Не удалось выполнить сканирование таблицы") from exc
