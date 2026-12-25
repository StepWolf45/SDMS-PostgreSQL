from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    system_role: str
    data_role_id: int | None
    data_role_name: str | None = None
    is_active: bool


class AuthResponse(BaseModel):
    user: UserResponse
    csrf_token: str


class DataRoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str


class DataRoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=1000)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    system_role: str = Field(default="USER", pattern=r"^(ADMIN|USER)$")
    data_role_id: int | None = None


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=128)
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    data_role_id: int | None = None
    is_active: bool | None = None


class UserListResponse(BaseModel):
    items: list[UserResponse]


class DirectAccessView(BaseModel):
    schema_name: str
    table_name: str
    view_schema: str
    view_name: str


class DirectAccessGuide(BaseModel):
    role_name: str
    database_name: str
    views: list[DirectAccessView]


class DirectAccessResponse(DirectAccessGuide):
    password: str


class SourceTableResponse(BaseModel):
    schema_name: str
    table_name: str
    registered: bool


class RegisterTableRequest(BaseModel):
    schema_name: str = Field(min_length=1, max_length=63)
    table_name: str = Field(min_length=1, max_length=63)
    display_name: str | None = Field(default=None, max_length=200)


class RegisteredTableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    schema_name: str
    table_name: str
    display_name: str
    status: str
    view_schema: str
    view_name: str
    published_at: datetime | None
    last_error: str | None


class TableSummaryResponse(BaseModel):
    table: RegisteredTableResponse
    total_columns: int
    reviewed_columns: int
    sensitive_columns: int


class TableColumnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int
    ordinal_position: int
    column_name: str
    data_type: str
    is_nullable: bool
    is_primary_key: bool
    classification_status: str
    sensitivity_code: str | None
    sensitivity_level: int
    detection_confidence: float
    detection_reason: str
    match_ratio: float
    is_active: bool


class TableDetailResponse(BaseModel):
    table: RegisteredTableResponse
    columns: list[TableColumnResponse]
    latest_scan_id: int | None


class DiscoveryScanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int
    status: str
    sample_size: int
    started_at: datetime
    finished_at: datetime | None
    error: str | None


class ColumnReviewDecision(BaseModel):
    column_id: int
    classification_status: str = Field(pattern=r"^(CONFIRMED|NOT_SENSITIVE)$")
    sensitivity_code: str | None = Field(default=None, max_length=32)
    sensitivity_level: int = Field(default=0, ge=0, le=4)


class ClassificationReviewRequest(BaseModel):
    decisions: list[ColumnReviewDecision] = Field(min_length=1)


class SensitivityTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    description: str
    default_level: int
    default_mask_function: str
    default_mask_params: dict


class TableAccessInput(BaseModel):
    role_id: int | None = None
    user_id: int | None = None
    allowed: bool


class ColumnPolicyInput(BaseModel):
    column_id: int
    role_id: int | None = None
    user_id: int | None = None
    access_mode: str = Field(pattern=r"^(ORIGINAL|MASK|HIDE)$")
    mask_function: str | None = None
    mask_params: dict[str, Any] = Field(default_factory=dict)


class RowPolicyInput(BaseModel):
    column_id: int | None = None
    role_id: int | None = None
    user_id: int | None = None
    operator: str = Field(
        pattern=r"^(ALL|EQ|NE|LT|LE|GT|GE|IN|IS_NULL|IS_NOT_NULL|CURRENT_USER)$"
    )
    value: Any = None


class TablePoliciesRequest(BaseModel):
    table_access: list[TableAccessInput] = Field(default_factory=list)
    column_policies: list[ColumnPolicyInput] = Field(default_factory=list)
    row_policies: list[RowPolicyInput] = Field(default_factory=list)


class TableAccessResponse(TableAccessInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int


class ColumnPolicyResponse(ColumnPolicyInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int


class RowPolicyResponse(RowPolicyInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int


class TablePoliciesResponse(BaseModel):
    table_access: list[TableAccessResponse]
    column_policies: list[ColumnPolicyResponse]
    row_policies: list[RowPolicyResponse]


class RowsResponse(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    archived_at: datetime | None
    user_id: int | None
    username: str
    action: str
    outcome: str
    table_id: int | None
    table_name: str | None = None
    object_type: str | None
    object_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    request_id: str


class AuditListResponse(BaseModel):
    items: list[AuditEventResponse]
    total: int
    page: int
    page_size: int


class SqlAuditEventResponse(BaseModel):
    id: str
    occurred_at: str
    username: str
    database_name: str
    ip_address: str | None
    command: str
    relation: str
    object_type: str


class SqlAuditListResponse(BaseModel):
    configured: bool
    items: list[SqlAuditEventResponse]
    total: int
    page: int
    page_size: int


class ArchiveResponse(BaseModel):
    archived: int


class ConnectionRequest(BaseModel):
    name: str = Field(default="Внешняя PostgreSQL", min_length=2, max_length=200)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=63)
    admin_username: str = Field(min_length=1, max_length=64)
    admin_password: str = Field(min_length=1, max_length=256)
    runtime_password: str = Field(min_length=8, max_length=256)
    sslmode: str = Field(
        default="prefer",
        pattern=r"^(disable|allow|prefer|require|verify-ca|verify-full)$",
    )


class ConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    configured: bool = True
    name: str
    host: str
    port: int
    database_name: str
    admin_username: str
    runtime_username: str
    sslmode: str
    status: str
    last_error: str | None


class ConnectionTestResponse(BaseModel):
    success: bool
    version: str
