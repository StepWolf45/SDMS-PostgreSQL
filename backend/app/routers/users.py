from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import DataRole, SessionToken, User
from app.schemas import (
    DataRoleCreate,
    DataRoleResponse,
    DirectAccessResponse,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)
from app.security import password_hash, require_admin, require_csrf, user_response
from app.services.direct_access import (
    migrate_direct_source,
    provision_direct_user,
    set_direct_user_access,
    sync_published_metadata,
)

router = APIRouter(prefix="/api/admin", tags=["administration"])


@router.get("/users", response_model=UserListResponse)
def list_users(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> UserListResponse:
    users = session.scalars(select(User).order_by(User.id)).all()
    return UserListResponse(items=[user_response(session, user) for user in users])


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> UserResponse:
    username = payload.username.lower()
    if session.scalar(select(User).where(User.username == username)):
        raise HTTPException(status_code=409, detail="Пользователь с таким логином уже существует")
    if payload.data_role_id is not None and not session.get(DataRole, payload.data_role_id):
        raise HTTPException(status_code=422, detail="Роль доступа не найдена")
    user = User(
        username=username,
        password_hash=password_hash.hash(payload.password),
        full_name=payload.full_name,
        system_role=payload.system_role,
        data_role_id=payload.data_role_id,
        is_active=True,
    )
    session.add(user)
    session.flush()
    set_direct_user_access(session, user)
    record_audit(
        session,
        request,
        action="USER_CREATE",
        user=context.user,
        object_type="USER",
        object_id=str(user.id),
        details={"username": user.username, "data_role_id": user.data_role_id},
    )
    session.commit()
    return user_response(session, user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> UserResponse:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if payload.is_active is False and user.id == context.user.id:
        raise HTTPException(status_code=409, detail="Нельзя заблокировать текущую учётную запись")
    if "data_role_id" in payload.model_fields_set:
        if payload.data_role_id is not None and not session.get(DataRole, payload.data_role_id):
            raise HTTPException(status_code=422, detail="Роль доступа не найдена")
        user.data_role_id = payload.data_role_id
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.password is not None:
        user.password_hash = password_hash.hash(payload.password)
        session.execute(delete(SessionToken).where(SessionToken.user_id == user.id))
    if payload.is_active is not None:
        user.is_active = payload.is_active
        if not payload.is_active:
            session.execute(delete(SessionToken).where(SessionToken.user_id == user.id))
    set_direct_user_access(session, user)
    record_audit(
        session,
        request,
        action="USER_UPDATE",
        user=context.user,
        object_type="USER",
        object_id=str(user.id),
        details={"fields": sorted(payload.model_fields_set)},
    )
    session.commit()
    return user_response(session, user)


@router.post("/users/{user_id}/database-access", response_model=DirectAccessResponse)
def database_access(
    user_id: int,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.system_role != "USER" or not user.is_active:
        raise HTTPException(status_code=422, detail="SQL-доступ доступен только активному пользователю")
    migrate_direct_source(session)
    result = provision_direct_user(session, user, reset_password=True)
    sync_published_metadata(session)
    record_audit(
        session,
        request,
        action="DATABASE_ACCESS_RESET",
        user=context.user,
        object_type="USER",
        object_id=str(user.id),
        details={
            "role_name": result["role_name"],
            "database_name": result["database_name"],
            "view_count": len(result["views"]),
        },
    )
    session.commit()
    return result


@router.get("/roles", response_model=list[DataRoleResponse])
def list_roles(
    _: User = Depends(require_admin), session: Session = Depends(get_db)
) -> list[DataRole]:
    return list(session.scalars(select(DataRole).order_by(DataRole.name)).all())


@router.post("/roles", response_model=DataRoleResponse, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: DataRoleCreate,
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> DataRole:
    if session.scalar(select(DataRole).where(DataRole.name == payload.name.strip())):
        raise HTTPException(status_code=409, detail="Роль с таким названием уже существует")
    role = DataRole(name=payload.name.strip(), description=payload.description)
    session.add(role)
    session.flush()
    record_audit(
        session,
        request,
        action="ROLE_CREATE",
        user=context.user,
        object_type="ROLE",
        object_id=str(role.id),
        details={"name": role.name},
    )
    session.commit()
    return role
