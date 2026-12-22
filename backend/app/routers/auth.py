from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.database import get_db
from app.models import SessionToken, User
from app.schemas import AuthResponse, LoginRequest
from app.security import (
    get_auth_context,
    hash_token,
    password_hash,
    require_csrf,
    user_response,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def new_csrf_token(auth_session: SessionToken) -> str:
    csrf_token = token_urlsafe(32)
    auth_session.csrf_hash = hash_token(csrf_token)
    return csrf_token


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> AuthResponse:
    username = payload.username.lower()
    user = session.scalar(select(User).where(User.username == username))
    if user is None or not user.is_active or not password_hash.verify(payload.password, user.password_hash):
        record_audit(
            session,
            request,
            action="AUTH_LOGIN",
            outcome="FAILURE",
            username=username,
            details={"reason": "invalid_credentials"},
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный логин или пароль")

    now = datetime.now(UTC)
    raw_token = token_urlsafe(32)
    auth_session = SessionToken(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        csrf_hash="",
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        last_seen_at=now,
    )
    session.add(auth_session)
    session.execute(delete(SessionToken).where(SessionToken.expires_at <= now))
    user.last_login_at = now
    csrf_token = new_csrf_token(auth_session)
    record_audit(session, request, action="AUTH_LOGIN", user=user)
    session.commit()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return AuthResponse(user=user_response(session, user), csrf_token=csrf_token)


@router.get("/me", response_model=AuthResponse)
def me(
    context=Depends(get_auth_context), session: Session = Depends(get_db)
) -> AuthResponse:
    csrf_token = new_csrf_token(context.session)
    session.commit()
    return AuthResponse(
        user=user_response(session, context.user), csrf_token=csrf_token
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    context=Depends(require_csrf),
    session: Session = Depends(get_db),
) -> None:
    record_audit(session, request, action="AUTH_LOGOUT", user=context.user)
    session.delete(context.session)
    session.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
