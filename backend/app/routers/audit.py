from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.database import get_db
from app.models import AuditEvent, RegisteredTable, User
from app.schemas import ArchiveResponse, AuditEventResponse, AuditListResponse, SqlAuditListResponse
from app.security import require_admin, require_csrf
from app.services.pgaudit import read_pgaudit_events

router = APIRouter(prefix="/api/audit", tags=["audit"])
settings = get_settings()


@router.get("", response_model=AuditListResponse)
def list_events(
    table_id: int | None = None,
    username: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    category: str | None = Query(default=None, max_length=32),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    include_archived: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> AuditListResponse:
    filters = []
    if not include_archived:
        filters.append(AuditEvent.archived_at.is_(None))
    if table_id is not None:
        filters.append(AuditEvent.table_id == table_id)
    if username:
        filters.append(AuditEvent.username == username)
    if action:
        filters.append(AuditEvent.action == action)
    if category:
        filters.append(AuditEvent.details["sensitive_categories"].contains([category]))
    if date_from:
        filters.append(AuditEvent.occurred_at >= date_from)
    if date_to:
        filters.append(AuditEvent.occurred_at <= date_to)
    total = session.scalar(select(func.count(AuditEvent.id)).where(*filters)) or 0
    events = session.scalars(
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    table_ids = {event.table_id for event in events if event.table_id is not None}
    tables = {
        table.id: table
        for table in session.scalars(
            select(RegisteredTable).where(RegisteredTable.id.in_(table_ids or {0}))
        ).all()
    }
    items = []
    for event in events:
        response = AuditEventResponse.model_validate(event)
        response.table_name = tables[event.table_id].display_name if event.table_id in tables else None
        items.append(response)
    return AuditListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/sql", response_model=SqlAuditListResponse)
def sql_events(
    username: str | None = Query(default=None, max_length=64),
    relation: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    return read_pgaudit_events(session, username, relation, page, page_size)


@router.post("/archive", response_model=ArchiveResponse)
def archive_events(
    request: Request,
    context=Depends(require_csrf),
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> ArchiveResponse:
    cutoff = datetime.now(UTC) - timedelta(days=settings.audit_retention_days)
    result = session.execute(
        update(AuditEvent)
        .where(AuditEvent.occurred_at < cutoff, AuditEvent.archived_at.is_(None))
        .values(archived_at=datetime.now(UTC))
    )
    archived = result.rowcount or 0
    record_audit(
        session,
        request,
        action="AUDIT_ARCHIVE",
        user=context.user,
        details={"archived": archived, "older_than": cutoff.isoformat()},
    )
    session.commit()
    return ArchiveResponse(archived=archived)
