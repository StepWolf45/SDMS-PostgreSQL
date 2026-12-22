from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.credentials import decrypt_value
from app.database import engine as default_engine
from app.database import runtime_engine as default_runtime_engine
from app.models import DataSourceConfig


@dataclass
class SourceEngines:
    admin: Engine
    runtime: Engine
    source_key: str
    fingerprint: str


_cached: SourceEngines | None = None


def build_url(
    username: str,
    password: str,
    host: str,
    port: int,
    database: str,
    sslmode: str,
) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=username,
        password=password,
        host=host,
        port=port,
        database=database,
        query={"connect_timeout": "5", "sslmode": sslmode},
    )


def source_urls(session: Session, config: DataSourceConfig) -> tuple[URL, URL]:
    admin_url = build_url(
        config.admin_username,
        decrypt_value(session, config.admin_password_encrypted),
        config.host,
        config.port,
        config.database_name,
        config.sslmode,
    )
    runtime_url = build_url(
        config.runtime_username,
        decrypt_value(session, config.runtime_password_encrypted),
        config.host,
        config.port,
        config.database_name,
        config.sslmode,
    )
    return admin_url, runtime_url


def active_source_key(session: Session) -> str:
    config = session.get(DataSourceConfig, 1)
    return "external" if config and config.status == "READY" else "default"


def get_source_engines(session: Session) -> SourceEngines:
    global _cached
    config = session.get(DataSourceConfig, 1)
    if config is None or config.status != "READY":
        return SourceEngines(default_engine, default_runtime_engine, "default", "default")
    fingerprint = sha256(
        "|".join(
            (
                config.host,
                str(config.port),
                config.database_name,
                config.admin_username,
                config.admin_password_encrypted,
                config.runtime_username,
                config.runtime_password_encrypted,
                config.sslmode,
            )
        ).encode("utf-8")
    ).hexdigest()
    if _cached and _cached.fingerprint == fingerprint:
        return _cached
    reset_source_engines()
    admin_url, runtime_url = source_urls(session, config)
    _cached = SourceEngines(
        admin=create_engine(admin_url, pool_size=3, max_overflow=2, pool_pre_ping=True),
        runtime=create_engine(runtime_url, pool_size=5, max_overflow=5, pool_pre_ping=True),
        source_key="external",
        fingerprint=fingerprint,
    )
    return _cached


def reset_source_engines() -> None:
    global _cached
    if _cached is not None:
        _cached.admin.dispose()
        _cached.runtime.dispose()
        _cached = None
