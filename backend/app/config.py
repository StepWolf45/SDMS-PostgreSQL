from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SDMS_", env_file=".env", extra="ignore")

    app_name: str = "SDMS"
    database_url: str = "postgresql+psycopg://sdms_admin@localhost:55432/sdms"
    runtime_database_url: str = "postgresql+psycopg://sdms_runtime@localhost:55432/sdms"
    frontend_origin: str = "http://localhost:5173"
    session_cookie_name: str = "sdms_session"
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = "Admin123!"
    bootstrap_admin: bool = True
    bootstrap_demo_users: bool = True
    demo_user_password: str = "Demo123!"
    discovery_sample_size: int = 200
    audit_retention_days: int = 90
    audit_log_dir: str | None = None
    frontend_dist: str | None = None
    credentials_key: str | None = None
    ml_enabled: bool = False
    ml_model_path: str = "ml/artifacts/offline-softmax-v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
