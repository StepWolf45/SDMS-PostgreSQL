from app.services.discovery import detect_column, valid_inn, valid_luhn, valid_snils


def test_checksum_validators():
    assert valid_luhn("4111 1111 1111 1111")
    assert not valid_luhn("4111 1111 1111 1112")
    assert valid_inn("7707083893")
    assert valid_inn("500100732259")
    assert not valid_inn("7707083894")
    assert valid_snils("112-233-445 95")
    assert not valid_snils("112-233-445 96")


def test_content_detection_does_not_require_column_dictionary():
    email = detect_column("col_a", ["one@example.test", "none", "two@example.test"])
    card = detect_column("col_c", ["4111111111111111", "42", "5555555555554444"])
    phone = detect_column("note_text", ["Позвонить +7 (900) 111-22-33", "Текст"])
    assert email[0].detector_code == "EMAIL"
    assert card[0].detector_code == "BANK_CARD"
    assert phone[0].detector_code == "PHONE"


def test_medical_dictionary_excludes_department_names():
    assert detect_column("department", ["Терапия", "Кардиология", "Терапия"]) == []
    diagnosis = detect_column("diagnosis", ["I10 Артериальная гипертензия"])
    assert diagnosis[0].sensitivity_code == "PHI"


def test_address_rule_excludes_technical_identifiers():
    findings = detect_column("address_id", [1, 2, 3])
    assert all(finding.detector_code != "ADDRESS" for finding in findings)
    assert detect_column("address", ["г. Москва, ул. Ленина"])[0].detector_code == "ADDRESS"
