import csv
from collections import deque
from pathlib import Path

from app.config import get_settings
from app.connections import get_source_engines


def empty_page(page: int, page_size: int, configured: bool) -> dict:
    return {"configured": configured, "items": [], "total": 0, "page": page, "page_size": page_size}


def read_pgaudit_events(session, username: str | None, relation: str | None, page: int, page_size: int) -> dict:
    settings = get_settings()
    configured = bool(settings.audit_log_dir and Path(settings.audit_log_dir).is_dir())
    if not configured:
        return empty_page(page, page_size, False)
    database = get_source_engines(session).admin.url.database
    events = []
    files = sorted(
        Path(settings.audit_log_dir).glob("*.csv"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )[:2]
    for path in files:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as source:
            rows = deque(csv.reader(source), maxlen=3000)
        for row in rows:
            if len(row) < 33 or row[29] != "READ" or row[2] != database:
                continue
            relation_name = row[32].replace('"', '')
            if not relation_name.startswith("sdms_secure."):
                continue
            if username and username.lower() not in row[1].lower():
                continue
            if relation and relation.lower() not in relation_name.lower():
                continue
            events.append({
                "id": f"{row[3]}:{row[5]}:{row[6]}:{row[0]}",
                "occurred_at": row[0],
                "username": row[1],
                "database_name": row[2],
                "ip_address": row[4] or None,
                "command": row[30],
                "relation": relation_name,
                "object_type": row[31],
            })
    events.sort(key=lambda event: event["occurred_at"], reverse=True)
    total = len(events)
    offset = (page - 1) * page_size
    return {
        "configured": True,
        "items": events[offset:offset + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
