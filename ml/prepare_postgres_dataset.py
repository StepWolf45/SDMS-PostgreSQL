import json
import os
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, inspect, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "ml" / "data"

TABLE_SPLITS = {
    "actor": "train",
    "address": "train",
    "category": "train",
    "city": "train",
    "country": "train",
    "film_actor": "train",
    "film_category": "train",
    "inventory": "train",
    "language": "train",
    "rental": "train",
    "store": "train",
    "payment": "validation",
    "staff": "validation",
    "customer": "test",
    "film": "test",
}

SENSITIVE_LABELS = {
    ("address", "address"): "PII",
    ("address", "address2"): "PII",
    ("address", "district"): "PII",
    ("address", "phone"): "PII",
    ("address", "postal_code"): "PII",
    ("customer", "email"): "PII",
    ("customer", "first_name"): "PII",
    ("customer", "last_name"): "PII",
    ("payment", "amount"): "FIN",
    ("payment", "payment_date"): "FIN",
    ("staff", "email"): "PII",
    ("staff", "first_name"): "PII",
    ("staff", "last_name"): "PII",
    ("staff", "picture"): "PII",
    ("staff", "password"): "AUTH",
    ("staff", "username"): "AUTH",
}


def source_engine():
    configured_url = os.getenv("SDMS_POSTGRES_DATASET_URL")
    if configured_url:
        return create_engine(configured_url)
    from app.connections import get_source_engines
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        sources = get_source_engines(session)
        host_override = os.getenv("SDMS_POSTGRES_DATASET_HOST")
        if host_override:
            return create_engine(sources.admin.url.set(host=host_override))
        return sources.admin
    finally:
        session.close()


def serialize_value(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary:{len(value)} bytes>"
    if hasattr(value, "isoformat"):
        text = value.isoformat()
    elif isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False, default=str)
    else:
        text = str(value)
    return " ".join(text.split())[:500]


def build_rows(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names(schema="public")) - {"alembic_version"}
    expected = set(TABLE_SPLITS)
    if table_names != expected:
        missing = sorted(expected - table_names)
        extra = sorted(table_names - expected)
        raise ValueError(f"Unreviewed schema; missing={missing}, extra={extra}")
    rows = []
    for table_name in sorted(table_names):
        source = Table(table_name, MetaData(), schema="public", autoload_with=engine)
        query = select(source).limit(3)
        if source.primary_key.columns:
            query = query.order_by(*source.primary_key.columns)
        with engine.connect() as connection:
            sample_rows = connection.execute(query).mappings().all()
        for column in inspector.get_columns(table_name, schema="public"):
            name = column["name"]
            data_type = column["type"].compile(dialect=engine.dialect)
            values = [
                serialize_value(sample[name])
                for sample in sample_rows
                if sample[name] is not None
            ]
            label = SENSITIVE_LABELS.get((table_name, name), "NOT_SENSITIVE")
            text = (
                f"[TABLE] {table_name} [COLUMN] {name} [TYPE] {data_type} "
                f"[VALUES] {' | '.join(values)}"
            )
            rows.append({
                "example_id": f"dvdrental.{table_name}.{name}",
                "source_id": "dvdrental",
                "table_name": table_name,
                "column_name": name,
                "data_type": data_type,
                "values": values,
                "label": label,
                "subtype": "postgres_column",
                "text": text,
            })
    return rows


def main():
    engine = source_engine()
    try:
        rows = build_rows(engine)
    finally:
        engine.dispose()
    OUT.mkdir(parents=True, exist_ok=True)
    for split in ("train", "validation", "test"):
        selected = [row for row in rows if TABLE_SPLITS[row["table_name"]] == split]
        (OUT / f"postgres_{split}.jsonl").write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in selected) + "\n",
            encoding="utf-8",
        )
        print(split, len(selected), dict(sorted(Counter(row["label"] for row in selected).items())))
    (OUT / "postgres_all.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    print("all", len(rows), dict(sorted(Counter(row["label"] for row in rows).items())))


if __name__ == "__main__":
    main()
