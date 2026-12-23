from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ContextKey(Base):
    __tablename__ = "context_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    secret: Mapped[str] = mapped_column(String(64))


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("system_role IN ('ADMIN', 'USER')", name="system_role"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    system_role: Mapped[str] = mapped_column(String(16), default="USER")
    data_role_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.data_roles.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DataRole(TimestampMixin, Base):
    __tablename__ = "data_roles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")


class SessionToken(Base):
    __tablename__ = "session_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sdms.users.id", ondelete="CASCADE"))
    csrf_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SensitivityType(Base):
    __tablename__ = "sensitivity_types"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    default_level: Mapped[int] = mapped_column(Integer)
    default_mask_function: Mapped[str] = mapped_column(String(32), default="FULL")
    default_mask_params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class DataSourceConfig(TimestampMixin, Base):
    __tablename__ = "data_source_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer)
    database_name: Mapped[str] = mapped_column(String(63))
    admin_username: Mapped[str] = mapped_column(String(64))
    admin_password_encrypted: Mapped[str] = mapped_column(Text)
    runtime_username: Mapped[str] = mapped_column(String(64), default="sdms_runtime")
    runtime_password_encrypted: Mapped[str] = mapped_column(Text)
    sslmode: Mapped[str] = mapped_column(String(16), default="prefer")
    status: Mapped[str] = mapped_column(String(16), default="READY")
    last_error: Mapped[str | None] = mapped_column(Text)


class RegisteredTable(TimestampMixin, Base):
    __tablename__ = "registered_tables"
    __table_args__ = (
        UniqueConstraint("source_key", "schema_name", "table_name", name="uq_registered_tables_source_schema_table"),
        Index("ix_registered_tables_source_key", "source_key"),
        CheckConstraint(
            "status IN ('REGISTERED', 'SCANNING', 'SCANNED', 'CONFIGURED', 'PUBLISHED', 'ERROR', 'DELETED')",
            name="status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    schema_name: Mapped[str] = mapped_column(String(63))
    table_name: Mapped[str] = mapped_column(String(63))
    display_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="REGISTERED")
    view_schema: Mapped[str] = mapped_column(String(63), default="sdms_secure")
    view_name: Mapped[str] = mapped_column(String(63), unique=True)
    schema_signature: Mapped[str] = mapped_column(String(64), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("sdms.users.id"))
    source_key: Mapped[str] = mapped_column(String(16), default="default", server_default="default")


class TableColumn(Base):
    __tablename__ = "table_columns"
    __table_args__ = (
        UniqueConstraint("table_id", "column_name", name="uq_table_columns_table_id_column_name"),
        UniqueConstraint("table_id", "ordinal_position", name="uq_table_columns_table_id_ordinal_position"),
        CheckConstraint(
            "classification_status IN ('UNREVIEWED', 'CONFIRMED', 'NOT_SENSITIVE')",
            name="classification_status",
        ),
        CheckConstraint("sensitivity_level BETWEEN 0 AND 4", name="sensitivity_level"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="CASCADE")
    )
    ordinal_position: Mapped[int] = mapped_column(Integer)
    column_name: Mapped[str] = mapped_column(String(63))
    data_type: Mapped[str] = mapped_column(String(100))
    is_nullable: Mapped[bool] = mapped_column(Boolean, default=True)
    is_primary_key: Mapped[bool] = mapped_column(Boolean, default=False)
    classification_status: Mapped[str] = mapped_column(String(16), default="UNREVIEWED")
    sensitivity_code: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("sdms.sensitivity_types.code", ondelete="RESTRICT")
    )
    sensitivity_level: Mapped[int] = mapped_column(Integer, default=0)
    detection_confidence: Mapped[float] = mapped_column(Float, default=0)
    detection_reason: Mapped[str] = mapped_column(Text, default="")
    match_ratio: Mapped[float] = mapped_column(Float, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class DiscoveryScan(Base):
    __tablename__ = "discovery_scans"
    __table_args__ = (
        CheckConstraint("status IN ('RUNNING', 'COMPLETED', 'FAILED')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="CASCADE")
    )
    started_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("sdms.users.id"))
    status: Mapped[str] = mapped_column(String(16), default="RUNNING")
    sample_size: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class ScanFinding(Base):
    __tablename__ = "scan_findings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.discovery_scans.id", ondelete="CASCADE")
    )
    column_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.table_columns.id", ondelete="CASCADE")
    )
    detector_code: Mapped[str] = mapped_column(String(64))
    sensitivity_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("sdms.sensitivity_types.code")
    )
    confidence: Mapped[float] = mapped_column(Float)
    match_ratio: Mapped[float] = mapped_column(Float)
    matched_rows: Mapped[int] = mapped_column(Integer, default=0)
    sample_rows: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str] = mapped_column(Text)
    row_numbers: Mapped[list[int]] = mapped_column(JSONB, default=list)


class TableAccess(Base):
    __tablename__ = "table_access"
    __table_args__ = (
        CheckConstraint(
            "(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)",
            name="scope",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="CASCADE")
    )
    role_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.data_roles.id", ondelete="CASCADE")
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.users.id", ondelete="CASCADE")
    )
    allowed: Mapped[bool] = mapped_column(Boolean, default=False)


class ColumnPolicy(Base):
    __tablename__ = "column_policies"
    __table_args__ = (
        CheckConstraint(
            "(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)",
            name="scope",
        ),
        CheckConstraint("access_mode IN ('ORIGINAL', 'MASK', 'HIDE')", name="access_mode"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="CASCADE")
    )
    column_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.table_columns.id", ondelete="CASCADE")
    )
    role_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.data_roles.id", ondelete="CASCADE")
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.users.id", ondelete="CASCADE")
    )
    access_mode: Mapped[str] = mapped_column(String(16))
    mask_function: Mapped[str | None] = mapped_column(String(32))
    mask_params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class RowPolicy(Base):
    __tablename__ = "row_policies"
    __table_args__ = (
        CheckConstraint(
            "(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)",
            name="scope",
        ),
        CheckConstraint(
            "operator IN ('ALL', 'EQ', 'NE', 'LT', 'LE', 'GT', 'GE', 'IN', 'IS_NULL', 'IS_NOT_NULL', 'CURRENT_USER')",
            name="operator",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    table_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="CASCADE")
    )
    column_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.table_columns.id", ondelete="CASCADE")
    )
    role_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.data_roles.id", ondelete="CASCADE")
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.users.id", ondelete="CASCADE")
    )
    operator: Mapped[str] = mapped_column(String(16), default="ALL")
    value: Mapped[Any | None] = mapped_column(JSONB)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_occurred_at", "occurred_at"),
        Index("ix_audit_events_archived_at", "archived_at"),
        Index("ix_audit_events_table_id", "table_id"),
        Index("ix_audit_events_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.users.id", ondelete="SET NULL")
    )
    username: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(16), default="SUCCESS")
    table_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sdms.registered_tables.id", ondelete="SET NULL")
    )
    object_type: Mapped[str | None] = mapped_column(String(32))
    object_id: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str] = mapped_column(String(36))
