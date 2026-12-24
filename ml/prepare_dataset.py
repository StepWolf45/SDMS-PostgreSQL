import json
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 20261224
LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ml" / "data"

DOMAINS = {
    "clinic": ["patients", "medical_records", "appointments"],
    "employees": ["employees", "payroll", "staff"],
    "students": ["students", "enrollments", "university_grades"],
    "orders": ["orders", "customers", "payments"],
    "access": ["accounts", "access_logs", "api_clients"],
    "warehouse": ["inventory", "shipments", "warehouse_operations"],
}
SPLITS = {
    "train": ["clinic", "employees", "orders", "access"],
    "validation": ["students"],
    "test": ["warehouse"],
}
SUBTYPES = {
    "PII": ["full_name", "birth_date", "passport", "snils", "inn", "phone", "email", "address"],
    "PHI": ["diagnosis", "medical_notes", "analysis_result", "complaints", "prescription"],
    "FIN": ["card_number", "bank_account", "salary", "transaction_amount"],
    "AUTH": ["password_hash", "api_token", "jwt", "secret_key"],
    "NOT_SENSITIVE": [
        "id", "department", "organization", "job_title", "product", "order_id",
        "quantity", "comment", "region", "status", "generic_date", "transaction_id",
    ],
}
COLUMN_NAMES = {
    "full_name": ["full_name", "fio", "client_name", "patient_name", "employee_name", "ФИО", "col_a"],
    "birth_date": ["birth_date", "dob", "date_of_birth", "дата_рождения", "col_b"],
    "passport": ["passport_number", "passport", "паспорт", "doc_number"],
    "snils": ["snils", "снилс", "pension_number"],
    "inn": ["inn", "inn_number", "инн", "tax_id"],
    "phone": ["phone", "mobile", "telephone", "контактный_телефон", "col_c"],
    "email": ["email", "e_mail", "mail", "contact_email", "col_d"],
    "address": ["address", "home_address", "адрес", "residence"],
    "diagnosis": ["diagnosis", "diagnos", "заболевание", "medical_conclusion"],
    "medical_notes": ["medical_notes", "anamnesis", "жалобы", "note_text", "history"],
    "analysis_result": ["analysis_result", "test_result", "результат_анализа", "lab_value"],
    "complaints": ["complaints", "symptoms", "жалобы_пациента", "reason"],
    "prescription": ["prescription", "treatment", "назначение", "therapy"],
    "card_number": ["card_number", "bank_card", "pan", "номер_карты", "col_c"],
    "bank_account": ["bank_account", "account_number", "расчетный_счет", "account"],
    "salary": ["salary", "income", "wage", "зарплата", "amount"],
    "transaction_amount": ["transaction_amount", "payment_amount", "amount", "sum", "сумма_оплаты"],
    "password_hash": ["password_hash", "password", "passwd", "pwd_hash", "пароль"],
    "api_token": ["api_token", "api_key", "access_token", "secret", "token"],
    "jwt": ["jwt", "jwt_token", "bearer_token", "auth_token"],
    "secret_key": ["secret_key", "private_key", "client_secret", "encryption_key"],
    "id": ["id", "record_id", "entity_id", "number"],
    "department": ["department", "dept", "unit", "отдел", "подразделение"],
    "organization": ["organization", "company", "employer", "организация"],
    "job_title": ["job_title", "position", "должность", "role_name"],
    "product": ["product", "product_name", "item_name", "товар"],
    "order_id": ["order_id", "order_number", "номер_заказа", "purchase_id"],
    "quantity": ["quantity", "qty", "amount", "count", "количество"],
    "comment": ["comment", "note", "description", "примечание", "misc"],
    "region": ["region", "warehouse_region", "регион", "area"],
    "status": ["status", "state", "order_status", "состояние"],
    "generic_date": ["created_at", "updated_at", "event_date", "date"],
    "transaction_id": ["transaction_id", "operation_id", "external_id", "txn"],
}
FIRST_NAMES = ["Иван", "Анна", "Олег", "Мария", "Дмитрий", "Елена", "Сергей", "Ольга", "Алексей", "Наталья"]
LAST_NAMES = ["Иванов", "Петрова", "Сидоров", "Кузнецова", "Смирнов", "Орлова", "Волков", "Морозова", "Соколов", "Захарова"]
PATRONYMIC = ["Иванович", "Сергеевна", "Петрович", "Олеговна", "Дмитриевич", "Андреевна", "Алексеевич", "Викторовна"]
CITIES = ["Москва", "Санкт-Петербург", "Казань", "Новосибирск", "Екатеринбург", "Самара", "Тула", "Пермь"]
STREETS = ["Тестовая", "Ленина", "Мира", "Садовая", "Полевая", "Набережная", "Школьная", "Центральная"]
DIAGNOSES = [
    "J06.9 Острая респираторная инфекция",
    "I10 Артериальная гипертензия",
    "E11.9 Сахарный диабет 2 типа",
    "J45.0 Астма аллергическая",
    "M54.5 Боль в пояснице",
    "Z00.0 Общий медицинский осмотр",
]
DEPARTMENTS = ["Терапия", "Кардиология", "Неврология", "Педиатрия", "Хирургия", "Лаборатория", "Склад", "Продажи", "Логистика"]
ORGANIZATIONS = ["Первая городская больница", "ООО Пример", "Северо-Западный университет", "Логистика Плюс", "Открытая библиотека"]
JOBS = ["Врач-терапевт", "Кардиолог", "Инженер", "Бухгалтер", "Кладовщик", "Преподаватель", "Менеджер"]
PRODUCTS = ["Тонометр", "Упаковка", "Клавиатура", "Медицинские перчатки", "Учебник", "Термометр"]
COMMENTS = [
    "Обычное примечание без реквизитов",
    "Запись создана автоматически",
    "Проверка выполнена",
    "Дополнительные сведения отсутствуют",
    "Номер договора 12345",
    "Синтетическая строка для тестирования",
]


def digits(rng, count):
    return "".join(rng.choice("0123456789") for _ in range(count))


def luhn(number):
    total = 0
    parity = len(number) % 2
    for index, character in enumerate(number):
        digit = int(character)
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def card(rng):
    while True:
        number = "4" + digits(rng, 15)
        if luhn(number):
            return number


def value_for(subtype, rng):
    if subtype == "full_name":
        return f"{rng.choice(LAST_NAMES)} {rng.choice(FIRST_NAMES)} {rng.choice(PATRONYMIC)}"
    if subtype == "birth_date":
        start = date(1955, 1, 1)
        return (start + timedelta(days=rng.randrange(0, 18_000))).isoformat()
    if subtype == "passport":
        return f"{digits(rng, 2)} {digits(rng, 2)} {digits(rng, 6)}"
    if subtype == "snils":
        return f"{digits(rng, 3)}-{digits(rng, 3)}-{digits(rng, 3)} {digits(rng, 2)}"
    if subtype == "inn":
        return digits(rng, rng.choice([10, 12]))
    if subtype == "phone":
        return f"+7 (9{digits(rng, 2)}) {digits(rng, 3)}-{digits(rng, 2)}-{digits(rng, 2)}"
    if subtype == "email":
        return f"user{rng.randrange(10000)}@example.test"
    if subtype == "address":
        return f"г. {rng.choice(CITIES)}, ул. {rng.choice(STREETS)}, д. {rng.randrange(1, 100)}"
    if subtype == "diagnosis":
        return rng.choice(DIAGNOSES)
    if subtype == "medical_notes":
        return rng.choice([
            "Жалобы на кашель и температуру 37,8",
            "Контроль артериального давления два раза в день",
            "Плановое наблюдение кардиолога",
            "Показаний для лечения нет",
        ])
    if subtype == "analysis_result":
        return f"Глюкоза {rng.uniform(3.5, 9.5):.1f} ммоль/л; холестерин {rng.uniform(2.8, 7.5):.1f}"
    if subtype == "complaints":
        return rng.choice(["Головная боль", "Кашель и слабость", "Боль в груди", "Повышенное давление"])
    if subtype == "prescription":
        return rng.choice(["Ингалятор по показаниям", "Диета и контроль глюкозы", "Повторный осмотр через 14 дней"])
    if subtype == "card_number":
        return card(rng)
    if subtype == "bank_account":
        return digits(rng, 20)
    if subtype in ("salary", "transaction_amount"):
        return f"{rng.randrange(1000, 250000)}.{rng.randrange(100):02d}"
    if subtype == "password_hash":
        return "$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw"
    if subtype == "api_token":
        return f"sk_test_{digits(rng, 6)}"
    if subtype == "jwt":
        return "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"
    if subtype == "secret_key":
        return f"key_{digits(rng, 16)}"
    if subtype == "id":
        return str(rng.randrange(1, 1_000_000))
    if subtype == "department":
        return rng.choice(DEPARTMENTS)
    if subtype == "organization":
        return rng.choice(ORGANIZATIONS)
    if subtype == "job_title":
        return rng.choice(JOBS)
    if subtype == "product":
        return rng.choice(PRODUCTS)
    if subtype == "order_id":
        return digits(rng, rng.choice([6, 10, 16]))
    if subtype == "quantity":
        return str(rng.randrange(1, 500))
    if subtype == "comment":
        return rng.choice(COMMENTS)
    if subtype == "region":
        return rng.choice(CITIES)
    if subtype == "status":
        return rng.choice(["NEW", "PAID", "ARCHIVED", "ACTIVE", "DISABLED"])
    if subtype == "generic_date":
        return (date(2020, 1, 1) + timedelta(days=rng.randrange(0, 2400))).isoformat()
    if subtype == "transaction_id":
        return digits(rng, 16)
    raise ValueError(subtype)


def main():
    rng = random.Random(SEED)
    rows = []
    serial = 0
    for source, table_names in DOMAINS.items():
        for index in range(1000):
            label = LABELS[index % len(LABELS)]
            subtypes = SUBTYPES[label]
            subtype = subtypes[(index // len(LABELS)) % len(subtypes)]
            serial += 1
            row = {
                "example_id": f"ex_{serial:06d}",
                "source_id": source,
                "table_name": table_names[index % len(table_names)],
                "column_name": COLUMN_NAMES[subtype][index % len(COLUMN_NAMES[subtype])],
                "data_type": "text",
                "values": [value_for(subtype, rng) for _ in range(2)],
                "label": label,
                "subtype": subtype,
            }
            row["text"] = (
                f"[TABLE] {row['table_name']} [COLUMN] {row['column_name']} "
                f"[TYPE] {row['data_type']} [VALUES] {' | '.join(row['values'])}"
            )
            rows.append(row)
    rng.shuffle(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {
        "name": "SDMS-RU-Synthetic-v1",
        "seed": SEED,
        "examples": len(rows),
        "labels": LABELS,
        "splits": SPLITS,
        "real_personal_data": False,
        "split_unit": "source_id",
        "generation": "Deterministic templates with random values and domain variation",
    }
    for split, sources in SPLITS.items():
        selected = [row for row in rows if row["source_id"] in sources]
        (OUT / f"{split}.jsonl").write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in selected) + "\n",
            encoding="utf-8",
        )
        summary[split] = {
            "examples": len(selected),
            "labels": dict(sorted(Counter(row["label"] for row in selected).items())),
            "sources": sources,
        }
    (OUT / "dataset_card.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert len({row["example_id"] for row in rows}) == len(rows)
    assert all(row["values"] for row in rows)
    assert all(row["label"] in LABELS for row in rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
