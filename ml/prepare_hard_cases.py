import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ml" / "data"

CASES = [
    ("full_name", "Иванов Иван Иванович", "PII", "full_name"),
    ("fio", "ООО Ромашка", "NOT_SENSITIVE", "organization"),
    ("birth_date", "1985-04-12", "PII", "birth_date"),
    ("event_date", "1985-04-12", "NOT_SENSITIVE", "generic_date"),
    ("phone", "+7 (916) 123-45-67", "PII", "phone"),
    ("department", "Кардиология", "NOT_SENSITIVE", "department"),
    ("organization", "Первая городская больница", "NOT_SENSITIVE", "organization"),
    ("comment", "Позвонить Иванову по +7 (916) 123-45-67", "PII", "phone"),
    ("comment", "Контакты отсутствуют", "NOT_SENSITIVE", "comment"),
    ("address", "г. Москва, ул. Ленина, д. 5", "PII", "address"),
    ("diagnosis", "I10 Артериальная гипертензия", "PHI", "diagnosis"),
    ("diagnosis", "Диагноз не установлен", "NOT_SENSITIVE", "comment"),
    ("department", "I10", "NOT_SENSITIVE", "department"),
    ("complaints", "Головная боль", "PHI", "complaints"),
    ("medical_notes", "Показаний для лечения нет", "PHI", "medical_notes"),
    ("medical_notes", "Оборудование исправно", "NOT_SENSITIVE", "comment"),
    ("analysis_result", "Глюкоза 5.5 ммоль/л", "PHI", "analysis_result"),
    ("product", "Глюкометр", "NOT_SENSITIVE", "product"),
    ("diagnosis", "J06.9 Острая респираторная инфекция", "PHI", "diagnosis"),
    ("department", "Терапия", "NOT_SENSITIVE", "department"),
    ("card_number", "4111111111111111", "FIN", "card_number"),
    ("order_id", "4111111111111111", "NOT_SENSITIVE", "order_id"),
    ("transaction_id", "4111111111111111", "NOT_SENSITIVE", "transaction_id"),
    ("salary", "95000.00", "FIN", "salary"),
    ("quantity", "95000", "NOT_SENSITIVE", "quantity"),
    ("bank_account", "40702810123456789012", "FIN", "bank_account"),
    ("order_id", "40702810123456789012", "NOT_SENSITIVE", "order_id"),
    ("transaction_amount", "12500.50", "FIN", "transaction_amount"),
    ("amount", "5", "NOT_SENSITIVE", "quantity"),
    ("card_number", "1234567890123456", "FIN", "card_number"),
    ("password_hash", "$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw", "AUTH", "password_hash"),
    ("comment", "$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw", "AUTH", "password_hash"),
    ("description", "Пароль не требуется", "NOT_SENSITIVE", "comment"),
    ("api_token", "sk_test_123456", "AUTH", "api_token"),
    ("comment", "sk_test_123456", "AUTH", "api_token"),
    ("token", "not a token", "AUTH", "api_token"),
    ("job_title", "Tokenization specialist", "NOT_SENSITIVE", "job_title"),
    ("jwt", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl", "AUTH", "jwt"),
    ("product", "JWT-2000", "NOT_SENSITIVE", "product"),
    ("secret_key", "key_1234567890", "AUTH", "secret_key"),
    ("department", "Неврология", "NOT_SENSITIVE", "department"),
    ("organization", "Кардиологический центр", "NOT_SENSITIVE", "organization"),
    ("job_title", "Кардиолог", "NOT_SENSITIVE", "job_title"),
    ("product", "Тонометр", "NOT_SENSITIVE", "product"),
    ("comment", "Пациент просил перезвонить", "NOT_SENSITIVE", "comment"),
    ("comment", "Номер договора 12345", "NOT_SENSITIVE", "comment"),
    ("region", "Москва", "NOT_SENSITIVE", "region"),
    ("generic_date", "2026-01-01", "NOT_SENSITIVE", "generic_date"),
    ("quantity", "16", "NOT_SENSITIVE", "quantity"),
    ("transaction_id", "5555555555554444", "NOT_SENSITIVE", "transaction_id"),
]
TABLES = ["audit_orders", "audit_staff", "audit_inventory", "audit_notes", "audit_access"]


def varied_value(value, rng):
    return re.sub(r"\d", lambda _: str(rng.randrange(10)), value)


def make_variant(case, variant_index, source, table_prefix):
    column, value, label, subtype = case
    rng = random.Random(9100 + variant_index * 997 + len(value) * 17)
    value = varied_value(value, rng)
    return {
        "example_id": f"{source}_{variant_index:03d}",
        "source_id": source,
        "table_name": f"{table_prefix}_{variant_index % 7}",
        "column_name": column,
        "data_type": "text",
        "values": [value],
        "label": label,
        "subtype": subtype,
        "text": f"[TABLE] {table_prefix}_{variant_index % 7} [COLUMN] {column} [TYPE] text [VALUES] {value}",
    }


def main():
    rows = []
    for index, (column, value, label, subtype) in enumerate(CASES, 1):
        row = {
            "example_id": f"hard_{index:03d}",
            "source_id": "hard_holdout",
            "table_name": TABLES[index % len(TABLES)],
            "column_name": column,
            "data_type": "text",
            "values": [value],
            "label": label,
            "subtype": subtype,
        }
        row["text"] = f"[TABLE] {row['table_name']} [COLUMN] {column} [TYPE] text [VALUES] {value}"
        rows.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "hard_test.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    train_rows = []
    for variant in range(8):
        for case in CASES:
            train_rows.append(make_variant(case, variant * len(CASES) + CASES.index(case) + 1, "hard_train", "train"))
    validation_rows = []
    for variant in range(8, 10):
        for case in CASES:
            validation_rows.append(make_variant(case, variant * len(CASES) + CASES.index(case) + 1, "hard_validation", "validation"))
    (OUT / "hard_train.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in train_rows) + "\n", encoding="utf-8"
    )
    (OUT / "hard_validation.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in validation_rows) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(rows)} hard cases, {len(train_rows)} train variants, {len(validation_rows)} validation variants")


if __name__ == "__main__":
    main()
