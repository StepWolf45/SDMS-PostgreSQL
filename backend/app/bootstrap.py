import logging

from pwdlib import PasswordHash
from secrets import token_hex
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import ContextKey, DataRole, User

password_hash = PasswordHash.recommended()
logger = logging.getLogger(__name__)


def bootstrap() -> None:
    settings = get_settings()
    with SessionLocal.begin() as session:
        if session.get(ContextKey, 1) is None:
            session.add(ContextKey(id=1, secret=token_hex(32)))
        roles: dict[str, DataRole] = {}
        for name, description in (
            ("Оператор", "Работа с частично маскированными данными"),
            ("Аналитик", "Доступ к обезличенным данным для анализа"),
        ):
            role = session.scalar(select(DataRole).where(DataRole.name == name))
            if role is None:
                role = DataRole(name=name, description=description)
                session.add(role)
                session.flush()
            roles[name] = role

        admin = session.scalar(
            select(User).where(User.username == settings.bootstrap_admin_username)
        )
        if settings.bootstrap_admin and admin is None:
            session.add(
                User(
                    username=settings.bootstrap_admin_username,
                    password_hash=password_hash.hash(settings.bootstrap_admin_password),
                    full_name="Администратор системы",
                    system_role="ADMIN",
                    is_active=True,
                )
            )

        if settings.bootstrap_demo_users:
            for username, full_name, role_name in (
                ("operator", "Оператор демонстрационного контура", "Оператор"),
                ("analyst", "Аналитик демонстрационного контура", "Аналитик"),
            ):
                user = session.scalar(select(User).where(User.username == username))
                if user is None:
                    session.add(
                        User(
                            username=username,
                            password_hash=password_hash.hash(settings.demo_user_password),
                            full_name=full_name,
                            system_role="USER",
                            data_role_id=roles[role_name].id,
                            is_active=True,
                        )
                    )
    from app.services.direct_access import migrate_direct_source, provision_all_users

    with SessionLocal() as session:
        try:
            migrate_direct_source(session)
            provision_all_users(session)
        except Exception as exc:
            logger.warning("Direct database access initialization failed: %s", exc)

