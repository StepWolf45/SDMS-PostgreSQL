from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.connections import active_source_key
from app.database import get_db
from app.models import RegisteredTable, TableColumn, User
from app.schemas import (
    DirectAccessGuide,
    RegisteredTableResponse,
    RowsResponse,
    TableDetailResponse,
)
from app.security import get_current_user
from app.services.direct_access import direct_access_guide
from app.services.policies import has_table_access, read_published_rows

router = APIRouter(prefix="/api/data", tags=["data"])


@router.get("/direct-access", response_model=DirectAccessGuide)
def direct_access(
    user: User = Depends(get_current_user), session: Session = Depends(get_db)
) -> dict:
    return direct_access_guide(session, user)


def accessible_table(session: Session, table_id: int, user: User) -> RegisteredTable:
    registered = session.get(RegisteredTable, table_id)
    if (
        registered is None
        or registered.source_key != active_source_key(session)
        or not has_table_access(session, registered, user)
    ):
        raise HTTPException(status_code=404, detail="Таблица недоступна")
    return registered


@router.get("/tables", response_model=list[RegisteredTableResponse])
def list_tables(
    user: User = Depends(get_current_user), session: Session = Depends(get_db)
) -> list[RegisteredTable]:
    tables = session.scalars(
        select(RegisteredTable)
        .where(
            RegisteredTable.status == "PUBLISHED",
            RegisteredTable.source_key == active_source_key(session),
        )
        .order_by(RegisteredTable.display_name)
    ).all()
    return [table for table in tables if has_table_access(session, table, user)]


@router.get("/tables/{table_id}", response_model=TableDetailResponse)
def table_detail(
    table_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> TableDetailResponse:
    registered = accessible_table(session, table_id, user)
    columns = session.scalars(
        select(TableColumn)
        .where(TableColumn.table_id == table_id, TableColumn.is_active.is_(True))
        .order_by(TableColumn.ordinal_position)
    ).all()
    return TableDetailResponse(
        table=RegisteredTableResponse.model_validate(registered),
        columns=list(columns),
        latest_scan_id=None,
    )


@router.get("/tables/{table_id}/rows", response_model=RowsResponse)
def table_rows(
    table_id: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> RowsResponse:
    registered = accessible_table(session, table_id, user)
    result = read_published_rows(session, registered, user, page, page_size)
    categories = sorted(
        set(
            session.scalars(
                select(TableColumn.sensitivity_code).where(
                    TableColumn.table_id == table_id,
                    TableColumn.is_active.is_(True),
                    TableColumn.sensitivity_code.is_not(None),
                )
            ).all()
        )
    )
    record_audit(
        session,
        request,
        action="DATA_READ",
        user=user,
        table_id=table_id,
        object_type="TABLE",
        object_id=str(table_id),
        details={
            "page": page,
            "page_size": page_size,
            "returned_rows": len(result["items"]),
            "available_rows": result["total"],
            "sensitive_categories": categories,
            "masking_applied": bool(categories),
        },
    )
    session.commit()
    return RowsResponse.model_validate(result)
