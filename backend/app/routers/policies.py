from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.connections import active_source_key, get_source_engines
from app.database import get_db
from app.models import (
    ColumnPolicy,
    DataRole,
    RegisteredTable,
    RowPolicy,
    TableAccess,
    TableColumn,
    User,
)
from app.schemas import (
    RegisteredTableResponse,
    RowsResponse,
    TablePoliciesRequest,
    TablePoliciesResponse,
)
from app.security import require_admin, require_csrf
from app.services.policies import (
    MASK_FUNCTIONS,
    PolicyError,
    preview_rows,
    publish_table,
    unpublish_table,
)
from app.services.target_sync import sync_target_metadata

router = APIRouter(prefix="/api/policies", tags=["policies"])


def get_table(session: Session, table_id: int) -> RegisteredTable:
    table = session.get(RegisteredTable, table_id)
    if table is None or table.source_key != active_source_key(session):
        raise HTTPException(status_code=404, detail="Таблица не найдена")
    return table


def validate_scope(session: Session, role_id: int | None, user_id: int | None) -> None:
    if (role_id is None) == (user_id is None):
        raise HTTPException(status_code=422, detail="Укажите ровно одну область: роль или пользователя")
    if role_id is not None and session.get(DataRole, role_id) is None:
        raise HTTPException(status_code=422, detail="Роль доступа не найдена")
    if user_id is not None and session.get(User, user_id) is None:
        raise HTTPException(status_code=422, detail="Пользователь не найден")


def validate_policies(
    session: Session, table_id: int, payload: TablePoliciesRequest
) -> None:
    columns = {
        column.id: column
        for column in session.scalars(
            select(TableColumn).where(
                TableColumn.table_id == table_id, TableColumn.is_active.is_(True)
            )
        ).all()
    }
    table_scopes = set()
    for policy in payload.table_access:
        validate_scope(session, policy.role_id, policy.user_id)
        scope = (policy.role_id, policy.user_id)
        if scope in table_scopes:
            raise HTTPException(status_code=422, detail="Повторяется правило доступа к таблице")
        table_scopes.add(scope)
    column_scopes = set()
    for policy in payload.column_policies:
        validate_scope(session, policy.role_id, policy.user_id)
        column = columns.get(policy.column_id)
        if column is None or not column.sensitivity_code:
            raise HTTPException(status_code=422, detail="Политика допускается только для чувствительного столбца таблицы")
        scope = (policy.column_id, policy.role_id, policy.user_id)
        if scope in column_scopes:
            raise HTTPException(status_code=422, detail="Повторяется политика столбца")
        column_scopes.add(scope)
        if policy.mask_function and policy.mask_function not in MASK_FUNCTIONS:
            raise HTTPException(status_code=422, detail="Неизвестная функция маскировки")
        if policy.access_mode == "MASK" and policy.mask_function is None and not column.sensitivity_code:
            raise HTTPException(status_code=422, detail="Не выбрана функция маскировки")
        if policy.access_mode != "MASK" and policy.mask_function is not None:
            raise HTTPException(status_code=422, detail="Функция задаётся только в режиме MASK")
    for policy in payload.row_policies:
        validate_scope(session, policy.role_id, policy.user_id)
        if policy.operator == "ALL":
            if policy.column_id is not None:
                raise HTTPException(status_code=422, detail="Правило ALL не использует столбец")
            continue
        if policy.column_id not in columns:
            raise HTTPException(status_code=422, detail="Столбец правила строк не найден")
        if policy.operator in ("CURRENT_USER", "IS_NULL", "IS_NOT_NULL"):
            if policy.value is not None:
                raise HTTPException(status_code=422, detail="Этот оператор не принимает значение")
        elif policy.operator == "IN":
            if not isinstance(policy.value, list) or not policy.value:
                raise HTTPException(status_code=422, detail="Для IN укажите непустой список значений")
        elif policy.value is None:
            raise HTTPException(status_code=422, detail="Для оператора требуется значение")


@router.get("/tables/{table_id}", response_model=TablePoliciesResponse)
def get_policies(
    table_id: int,
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> TablePoliciesResponse:
    get_table(session, table_id)
    return TablePoliciesResponse(
        table_access=list(session.scalars(select(TableAccess).where(TableAccess.table_id == table_id)).all()),
        column_policies=list(session.scalars(select(ColumnPolicy).where(
            ColumnPolicy.table_id == table_id,
            ColumnPolicy.column_id.in_(
                select(TableColumn.id).where(
                    TableColumn.table_id == table_id,
                    TableColumn.sensitivity_code.is_not(None),
                )
            ),
        )).all()),
        row_policies=list(session.scalars(select(RowPolicy).where(RowPolicy.table_id == table_id)).all()),
    )


@router.put("/tables/{table_id}", response_model=TablePoliciesResponse)
def replace_policies(
    table_id: int,
    payload: TablePoliciesRequest,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> TablePoliciesResponse:
    registered = get_table(session, table_id)
    validate_policies(session, table_id, payload)
    for model in (TableAccess, ColumnPolicy, RowPolicy):
        session.execute(delete(model).where(model.table_id == table_id))
    for policy in payload.table_access:
        session.add(TableAccess(table_id=table_id, **policy.model_dump()))
    for policy in payload.column_policies:
        session.add(ColumnPolicy(table_id=table_id, **policy.model_dump()))
    for policy in payload.row_policies:
        session.add(RowPolicy(table_id=table_id, **policy.model_dump()))
    session.flush()
    if registered.status == "PUBLISHED" and registered.source_key == "external":
        sync_target_metadata(session, registered, get_source_engines(session).admin)
    record_audit(
        session,
        request,
        action="POLICIES_UPDATE",
        user=context.user,
        table_id=table_id,
        object_type="TABLE",
        object_id=str(table_id),
        details={
            "table_access": len(payload.table_access),
            "column_policies": len(payload.column_policies),
            "row_policies": len(payload.row_policies),
        },
    )
    session.commit()
    return TablePoliciesResponse(
        table_access=list(session.scalars(select(TableAccess).where(TableAccess.table_id == table_id)).all()),
        column_policies=list(session.scalars(select(ColumnPolicy).where(
            ColumnPolicy.table_id == table_id,
            ColumnPolicy.column_id.in_(
                select(TableColumn.id).where(
                    TableColumn.table_id == table_id,
                    TableColumn.sensitivity_code.is_not(None),
                )
            ),
        )).all()),
        row_policies=list(session.scalars(select(RowPolicy).where(RowPolicy.table_id == table_id)).all()),
    )


@router.get("/mask-functions")
def mask_functions(_: User = Depends(require_admin)) -> list[dict[str, str]]:
    descriptions = {
        "FULL": "Полная маска",
        "PARTIAL": "Сохранить начало и конец",
        "EMAIL": "Маска email",
        "PHONE": "Последние цифры телефона",
        "CARD": "Последние 4 цифры карты",
        "DATE_YEAR": "Обобщить дату до года",
        "DATE_SHIFT": "Сместить дату",
        "NULL": "Скрыть значение",
        "NUMERIC_NOISE": "Детерминированный числовой шум",
        "HASH": "SHA-256 с солью",
        "PSEUDONYM": "Стабильный псевдоним",
    }
    return [{"code": code, "name": descriptions[code]} for code in sorted(MASK_FUNCTIONS)]


@router.post("/tables/{table_id}/publish", response_model=RegisteredTableResponse)
def publish(
    table_id: int,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> RegisteredTable:
    registered = get_table(session, table_id)
    try:
        publish_table(session, registered)
    except PolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="TABLE_PUBLISH",
        user=context.user,
        table_id=table_id,
        object_type="TABLE",
        object_id=str(table_id),
    )
    session.commit()
    return registered


@router.post("/tables/{table_id}/unpublish", response_model=RegisteredTableResponse)
def unpublish(
    table_id: int,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> RegisteredTable:
    registered = get_table(session, table_id)
    unpublish_table(session, registered)
    record_audit(
        session,
        request,
        action="TABLE_UNPUBLISH",
        user=context.user,
        table_id=table_id,
        object_type="TABLE",
        object_id=str(table_id),
    )
    session.commit()
    return registered


@router.get("/tables/{table_id}/preview", response_model=RowsResponse)
def preview(
    table_id: int,
    request: Request,
    user_id: int = Query(),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> RowsResponse:
    registered = get_table(session, table_id)
    target_user = session.get(User, user_id)
    if target_user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    try:
        result = preview_rows(session, registered, target_user, page, page_size)
    except PolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="DATA_PREVIEW",
        user=admin,
        table_id=table_id,
        object_type="TABLE",
        object_id=str(table_id),
        details={
            "target_user_id": user_id,
            "returned_rows": len(result["items"]),
            "available_rows": result["total"],
        },
    )
    session.commit()
    return RowsResponse.model_validate(result)
