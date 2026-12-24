from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.connections import active_source_key
from app.database import get_db
from app.models import ColumnPolicy, DiscoveryScan, RegisteredTable, SensitivityType, TableColumn, User
from app.schemas import (
    ClassificationReviewRequest,
    DiscoveryScanResponse,
    RegisteredTableResponse,
    RegisterTableRequest,
    SensitivityTypeResponse,
    SourceTableResponse,
    TableDetailResponse,
    TableSummaryResponse,
)
from app.security import require_admin, require_csrf
from app.services.catalog import (
    CatalogError,
    list_source_tables,
    register_table,
    scan_table,
)
from app.services.policies import delete_table_artifacts

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


def get_registered(session: Session, table_id: int) -> RegisteredTable:
    registered = session.get(RegisteredTable, table_id)
    if registered is None or registered.source_key != active_source_key(session):
        raise HTTPException(status_code=404, detail="Таблица не зарегистрирована")
    return registered


def active_columns(session: Session, table_id: int) -> list[TableColumn]:
    return list(
        session.scalars(
            select(TableColumn)
            .where(TableColumn.table_id == table_id, TableColumn.is_active.is_(True))
            .order_by(TableColumn.ordinal_position)
        ).all()
    )


@router.get("/source-tables", response_model=list[SourceTableResponse])
def source_tables(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> list[dict]:
    return list_source_tables(session)


@router.get("/sensitivity-types", response_model=list[SensitivityTypeResponse])
def sensitivity_types(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> list[SensitivityType]:
    return list(session.scalars(select(SensitivityType).order_by(SensitivityType.code)).all())


@router.get("/tables", response_model=list[TableSummaryResponse])
def registered_tables(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> list[TableSummaryResponse]:
    tables = session.scalars(
        select(RegisteredTable)
        .where(RegisteredTable.source_key == active_source_key(session))
        .order_by(RegisteredTable.id)
    ).all()
    result = []
    for registered in tables:
        columns = active_columns(session, registered.id)
        result.append(
            TableSummaryResponse(
                table=RegisteredTableResponse.model_validate(registered),
                total_columns=len(columns),
                reviewed_columns=sum(column.classification_status != "UNREVIEWED" for column in columns),
                sensitive_columns=sum(column.sensitivity_code is not None for column in columns),
            )
        )
    return result


@router.post(
    "/tables",
    response_model=RegisteredTableResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterTableRequest,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> RegisteredTable:
    duplicate = session.scalar(
        select(RegisteredTable).where(
            RegisteredTable.schema_name == payload.schema_name,
            RegisteredTable.table_name == payload.table_name,
            RegisteredTable.source_key == active_source_key(session),
        )
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Таблица уже зарегистрирована")
    try:
        registered = register_table(
            session,
            context.user,
            payload.schema_name,
            payload.table_name,
            payload.display_name,
        )
    except CatalogError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="TABLE_REGISTER",
        user=context.user,
        table_id=registered.id,
        object_type="TABLE",
        object_id=str(registered.id),
        details={"schema": registered.schema_name, "table": registered.table_name},
    )
    session.commit()
    return registered


@router.delete("/tables/{table_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_registration(
    table_id: int,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> None:
    registered = get_registered(session, table_id)
    delete_table_artifacts(session, registered)
    record_audit(
        session,
        request,
        action="TABLE_DELETE",
        user=context.user,
        table_id=registered.id,
        object_type="TABLE",
        object_id=str(registered.id),
        details={"schema": registered.schema_name, "table": registered.table_name},
    )
    session.commit()


@router.get("/tables/{table_id}", response_model=TableDetailResponse)
def table_detail(
    table_id: int,
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> TableDetailResponse:
    registered = get_registered(session, table_id)
    latest_scan = session.scalar(
        select(DiscoveryScan)
        .where(DiscoveryScan.table_id == table_id)
        .order_by(DiscoveryScan.id.desc())
        .limit(1)
    )
    return TableDetailResponse(
        table=RegisteredTableResponse.model_validate(registered),
        columns=active_columns(session, table_id),
        latest_scan_id=latest_scan.id if latest_scan else None,
    )


@router.post("/tables/{table_id}/scan", response_model=DiscoveryScanResponse)
def scan(
    table_id: int,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> DiscoveryScan:
    registered = get_registered(session, table_id)
    try:
        discovery_scan = scan_table(session, registered, context.user)
    except CatalogError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="TABLE_SCAN",
        user=context.user,
        table_id=registered.id,
        object_type="SCAN",
        object_id=str(discovery_scan.id),
        details={"sample_size": discovery_scan.sample_size},
    )
    session.commit()
    return discovery_scan


@router.post("/tables/{table_id}/review", response_model=TableDetailResponse)
def review(
    table_id: int,
    payload: ClassificationReviewRequest,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> TableDetailResponse:
    registered = get_registered(session, table_id)
    columns = active_columns(session, table_id)
    columns_by_id = {column.id: column for column in columns}
    decisions = payload.decisions
    if any(decision.column_id not in columns_by_id for decision in decisions):
        raise HTTPException(status_code=422, detail="Столбец не принадлежит таблице")
    for decision in decisions:
        column = columns_by_id[decision.column_id]
        if decision.classification_status == "NOT_SENSITIVE":
            column.classification_status = "NOT_SENSITIVE"
            column.sensitivity_code = None
            column.sensitivity_level = 0
            session.execute(delete(ColumnPolicy).where(ColumnPolicy.column_id == column.id))
            continue
        code = decision.sensitivity_code or column.sensitivity_code
        sensitivity = session.get(SensitivityType, code) if code else None
        if sensitivity is None:
            raise HTTPException(status_code=422, detail="Укажите тип чувствительности")
        column.classification_status = "CONFIRMED"
        column.sensitivity_code = sensitivity.code
        column.sensitivity_level = (
            decision.sensitivity_level or column.sensitivity_level or sensitivity.default_level
        )
    if registered.status == "PUBLISHED":
        from app.services.policies import unpublish_table

        unpublish_table(session, registered)
    if all(column.classification_status != "UNREVIEWED" for column in columns):
        registered.status = "CONFIGURED"
    else:
        registered.status = "SCANNED"
    record_audit(
        session,
        request,
        action="CLASSIFICATION_REVIEW",
        user=context.user,
        table_id=registered.id,
        object_type="TABLE",
        object_id=str(registered.id),
        details={"reviewed_columns": len(decisions)},
    )
    session.commit()
    return TableDetailResponse(
        table=RegisteredTableResponse.model_validate(registered),
        columns=columns,
        latest_scan_id=session.scalar(select(DiscoveryScan.id).where(DiscoveryScan.table_id == table_id).order_by(DiscoveryScan.id.desc()).limit(1)),
    )
