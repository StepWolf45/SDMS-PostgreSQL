DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sdms_runtime') THEN
        CREATE ROLE sdms_runtime LOGIN PASSWORD 'sdms_runtime' NOSUPERUSER NOINHERIT NOBYPASSRLS;
    ELSE
        ALTER ROLE sdms_runtime NOSUPERUSER NOINHERIT NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sdms_view_owner') THEN
        CREATE ROLE sdms_view_owner NOLOGIN NOSUPERUSER NOINHERIT NOBYPASSRLS;
    ELSE
        ALTER ROLE sdms_view_owner NOLOGIN NOSUPERUSER NOINHERIT NOBYPASSRLS;
    END IF;
END
$$;

DROP SCHEMA IF EXISTS demo CASCADE;
CREATE SCHEMA demo;

CREATE TABLE demo.patients (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name text NOT NULL,
    birth_date date,
    passport_number varchar(20),
    snils varchar(14),
    inn varchar(12),
    phone varchar(32),
    email varchar(255),
    address text,
    card_number varchar(19),
    diagnosis text,
    medical_notes text,
    password_hash text,
    api_token text,
    salary numeric(12, 2),
    department text NOT NULL,
    owner_id integer,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE demo.payments (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id integer NOT NULL REFERENCES demo.patients(id),
    card_number varchar(19),
    amount numeric(12, 2) NOT NULL,
    transaction_time timestamptz NOT NULL,
    region text NOT NULL,
    description text
);

CREATE TABLE demo.miscellaneous_records (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    col_a text,
    col_b text,
    col_c text,
    note_text text,
    department text NOT NULL,
    owner_id integer
);

INSERT INTO demo.patients (
    full_name, birth_date, passport_number, snils, inn, phone, email, address,
    card_number, diagnosis, medical_notes, password_hash, api_token, salary, department, owner_id
) VALUES
    ('Иванов Иван Иванович', '1985-04-12', '45 09 123456', '112-233-445 95', '7707083893', '+7 (916) 123-45-67', 'ivanov@example.test', 'г. Москва, ул. Тестовая, д. 1', '4111111111111111', 'J06.9 Острая респираторная инфекция', 'Жалобы на кашель, температура 37.8', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient001', 95000.00, 'Терапия', 2),
    ('Петрова Анна Сергеевна', '1992-11-03', '45 10 234567', '123-456-789 00', '500100732259', '+7 (925) 234-56-78', 'petrova@example.test', 'г. Москва, ул. Образцовая, д. 5', '5555555555554444', 'I10 Артериальная гипертензия', 'Контроль давления два раза в день', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient002', 110000.00, 'Кардиология', 3),
    ('Сидоров Алексей Петрович', '1978-07-25', '45 11 345678', '112-233-445 95', '7707083893', '+7 (903) 345-67-89', 'sidorov@example.test', 'г. Химки, ул. Ленина, д. 12', '4242424242424242', 'E11.9 Сахарный диабет 2 типа', 'Рекомендован контроль глюкозы', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient003', 87000.00, 'Терапия', 2),
    ('Кузнецова Мария Олеговна', '2001-02-14', '45 12 456789', '123-456-789 00', '500100732259', '+7 (909) 456-78-90', 'kuznetsova@example.test', 'г. Мытищи, пр. Мира, д. 8', '4000000000000002', 'J45.0 Астма аллергическая', 'Назначен ингалятор по показаниям', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient004', 72000.00, 'Терапия', 2),
    ('Смирнов Дмитрий Андреевич', '1969-09-09', '45 13 567890', '112-233-445 95', '7707083893', '+7 (915) 567-89-01', 'smirnov@example.test', 'г. Москва, ул. Полевая, д. 3', '5105105105105100', 'I25.1 Атеросклеротическая болезнь сердца', 'Плановое наблюдение кардиолога', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient005', 135000.00, 'Кардиология', 3),
    ('Орлова Елена Викторовна', '1996-06-30', '45 14 678901', '123-456-789 00', '500100732259', '+7 (926) 678-90-12', 'orlova@example.test', 'г. Москва, ул. Садовая, д. 19', '378282246310005', 'Z00.0 Общий медицинский осмотр', 'Показаний для лечения нет', '$argon2id$v=19$m=65536,t=3,p=4$ZGVtbw$ZGVtbw', 'sk_test_51DemoPatient006', 99000.00, 'Терапия', 2);

INSERT INTO demo.payments (patient_id, card_number, amount, transaction_time, region, description)
VALUES
    (1, '4111111111111111', 2500.00, '2026-12-01 10:30:00+03', 'Москва', 'Оплата первичного приёма'),
    (2, '5555555555554444', 4800.00, '2026-12-02 11:15:00+03', 'Москва', 'Консультация кардиолога'),
    (3, '4242424242424242', 1700.00, '2026-12-03 12:00:00+03', 'Московская область', 'Повторный приём'),
    (4, '4000000000000002', 3200.00, '2026-12-04 13:45:00+03', 'Московская область', 'Диагностическое обследование'),
    (5, '5105105105105100', 5100.00, '2026-12-05 14:20:00+03', 'Москва', 'Комплексное обследование'),
    (6, '378282246310005', 1500.00, '2026-12-06 15:10:00+03', 'Москва', 'Профилактический осмотр');

INSERT INTO demo.miscellaneous_records (col_a, col_b, col_c, note_text, department, owner_id)
VALUES
    ('sergey@example.test', '+7 (900) 111-22-33', '4111111111111111', 'Пациент просил перезвонить по номеру +7 (900) 111-22-33', 'Терапия', 2),
    ('not-an-email', 'Справка', '123456', 'Обычный текст без реквизитов', 'Терапия', 2),
    ('maria@example.test', '+7 (900) 444-55-66', '5555555555554444', 'Результаты анализа отправлены на maria@example.test', 'Кардиология', 3),
    ('Тестовое значение', 'Архив', '42', 'Номер договора 12345, дополнительные сведения отсутствуют', 'Кардиология', 3);
