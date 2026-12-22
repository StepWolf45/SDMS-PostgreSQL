from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import DataSourceConfig, User
from app.schemas import ConnectionRequest, ConnectionResponse, ConnectionTestResponse
from app.security import require_admin, require_csrf
from app.services.source_admin import (
    SourceConnectionError,
    connect_source,
    disconnect_source,
    test_source,
)

router = APIRouter(prefix="/api/admin/connection", tags=["connection"])


@router.get("")
def get_connection(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> dict:
    config = session.get(DataSourceConfig, 1)
    if config is None:
        return {"configured": False}
    return ConnectionResponse.model_validate(config).model_dump()


@router.post("/test", response_model=ConnectionTestResponse)
def test_connection(
    payload: ConnectionRequest,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> ConnectionTestResponse:
    try:
        version = test_source(payload)
    except SourceConnectionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="SOURCE_TEST",
        user=context.user,
        object_type="CONNECTION",
        object_id=payload.host,
        details={"host": payload.host, "port": payload.port, "database": payload.database_name},
    )
    session.commit()
    return ConnectionTestResponse(success=True, version=version)


@router.put("", response_model=ConnectionResponse)
def connect(
    payload: ConnectionRequest,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> DataSourceConfig:
    try:
        config = connect_source(session, payload)
    except SourceConnectionError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit(
        session,
        request,
        action="SOURCE_CONNECT",
        user=context.user,
        object_type="CONNECTION",
        object_id=str(config.id),
        details={
            "name": config.name,
            "host": config.host,
            "port": config.port,
            "database": config.database_name,
            "admin_username": config.admin_username,
        },
    )
    session.commit()
    return config


@router.delete("")
def disconnect(
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    disconnect_source(session)
    record_audit(
        session,
        request,
        action="SOURCE_DISCONNECT",
        user=context.user,
        object_type="CONNECTION",
        object_id="1",
    )
    session.commit()
    return {"configured": False}
