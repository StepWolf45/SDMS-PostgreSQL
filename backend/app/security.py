from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from hmac import compare_digest

from fastapi import Depends, HTTPException, Request, status
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import DataRole, SessionToken, User
from app.schemas import UserResponse

password_hash = PasswordHash.recommended()
settings = get_settings()


@dataclass
class AuthContext:
    user: User
    session: SessionToken


def hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def user_response(session: Session, user: User) -> UserResponse:
    role = session.get(DataRole, user.data_role_id) if user.data_role_id else None
    return UserResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        system_role=user.system_role,
        data_role_id=user.data_role_id,
        data_role_name=role.name if role else None,
        is_active=user.is_active,
    )


def get_auth_context(request: Request, session: Session = Depends(get_db)) -> AuthContext:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется вход")
    auth_session = session.scalar(
        select(SessionToken).where(SessionToken.token_hash == hash_token(token))
    )
    now = datetime.now(UTC)
    if auth_session is None or auth_session.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия недействительна")
    user = session.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Пользователь недоступен")
    request.state.auth_session = auth_session
    request.state.current_user = user
    return AuthContext(user=user, session=auth_session)


def get_current_user(context: AuthContext = Depends(get_auth_context)) -> User:
    return context.user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.system_role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Нужны права администратора")
    return user


def require_csrf(
    request: Request, context: AuthContext = Depends(get_auth_context)
) -> AuthContext:
    token = request.headers.get("X-CSRF-Token", "")
    valid = token and compare_digest(hash_token(token), context.session.csrf_hash)
    if not valid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недействительный CSRF-токен")
    return context
