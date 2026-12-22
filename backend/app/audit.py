from typing import Any
from uuid import uuid4

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def record_audit(
    session: Session,
    request: Request,
    action: str,
    outcome: str = "SUCCESS",
    user: User | None = None,
    username: str | None = None,
    table_id: int | None = None,
    object_type: str | None = None,
    object_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        user_id=user.id if user else None,
        username=(user.username if user else username) or "anonymous",
        action=action,
        outcome=outcome,
        table_id=table_id,
        object_type=object_type,
        object_id=object_id,
        details=details or {},
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", str(uuid4())),
    )
    session.add(event)
    return event
