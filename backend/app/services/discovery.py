import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.config import get_settings
from app.services.ml_inference import serialize_ml_value

logger = logging.getLogger(__name__)
_ml_detector = None
_ml_load_failed = False


def get_ml_detector():
    global _ml_detector, _ml_load_failed
    if not get_settings().ml_enabled or _ml_load_failed:
        return None
    if _ml_detector is None:
        try:
            from app.services.ml_inference import PurePythonMlDetector

            configured = Path(get_settings().ml_model_path)
            candidates = [configured] if configured.is_absolute() else [
                Path(__file__).resolve().parents[3] / configured,
                Path(__file__).resolve().parents[2] / configured,
            ]
            model_path = next(path for path in candidates if path.exists())
            _ml_detector = PurePythonMlDetector.load(model_path)
        except Exception as exc:
            _ml_load_failed = True
            logger.warning("ML detector is unavailable: %s", exc)
            return None
    return _ml_detector


@dataclass(frozen=True)
class Detector:
    code: str
    sensitivity_code: str
    level: int
    name_pattern: str
    value_pattern: str | None = None
    validator: Callable[[str], bool] | None = None
    metadata_confidence: float = 0.88
    content_threshold: float = 0.2

    def matches_name(self, column_name: str) -> bool:
        normalized = column_name.lower()
        if self.code == "ADDRESS" and normalized.endswith(("_id", "_number")):
            return False
        return re.search(self.name_pattern, normalized) is not None


@dataclass(frozen=True)
class Detection:
    detector_code: str
    sensitivity_code: str
    level: int
    confidence: float
    match_ratio: float
    matched_rows: int
    sample_rows: int
    reason: str
    row_numbers: list[int]


def ml_detection(column_name: str, values: list[Any], table_name: str = "", data_type: str = "text") -> Detection | None:
    detector = get_ml_detector()
    if detector is None:
        return None
    sample_values = [serialize_ml_value(value) for value in values if value is not None][:3]
    text = (
        f"[TABLE] {table_name or 'table'} [COLUMN] {column_name} "
        f"[TYPE] {data_type or 'text'} [VALUES] {' | '.join(sample_values)}"
    )
    prediction = detector.predict(text)
    if prediction.label == "NOT_SENSITIVE":
        return None
    levels = {"PII": 3, "PHI": 4, "FIN": 4, "AUTH": 4, "COMMERCIAL": 3}
    reason = f"ML TF-IDF classifier; p={prediction.confidence:.3f}"
    if prediction.needs_review:
        reason += "; требуется проверка администратора"
    return Detection(
        detector_code="ML_TFIDF_V1",
        sensitivity_code=prediction.label,
        level=levels[prediction.label],
        confidence=round(prediction.confidence, 3),
        match_ratio=0.0,
        matched_rows=0,
        sample_rows=len([value for value in values if value is not None and str(value).strip()]),
        reason=reason,
        row_numbers=[],
    )


def digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def valid_phone(value: str) -> bool:
    number = digits(value)
    return (len(number) == 11 and number.startswith(("7", "8"))) or (
        value.strip().startswith("+") and 10 <= len(number) <= 15
    )


def valid_luhn(value: str) -> bool:
    number = digits(value)
    if not 13 <= len(number) <= 19 or len(set(number)) == 1:
        return False
    checksum = 0
    parity = len(number) % 2
    for index, character in enumerate(number):
        digit = int(character)
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def valid_inn(value: str) -> bool:
    number = digits(value)
    if number not in value or len(number) not in (10, 12) or len(set(number)) == 1:
        return False

    def checksum(numbers: str, weights: list[int]) -> int:
        return sum(int(number) * weight for number, weight in zip(numbers, weights)) % 11 % 10

    if len(number) == 10:
        return checksum(number[:9], [2, 4, 10, 3, 5, 9, 4, 6, 8]) == int(number[9])
    first = checksum(number[:10], [7, 2, 4, 10, 3, 5, 9, 4, 6, 8])
    second = checksum(number[:11], [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8])
    return first == int(number[10]) and second == int(number[11])


def valid_snils(value: str) -> bool:
    number = digits(value)
    if len(number) != 11 or len(set(number)) == 1:
        return False
    checksum = sum(int(number[index]) * (9 - index) for index in range(9))
    if checksum < 100:
        expected = checksum
    elif checksum in (100, 101):
        expected = 0
    else:
        expected = checksum % 101
        if expected == 100:
            expected = 0
    return expected == int(number[9:])


DETECTORS = (
    Detector("EMAIL", "PII", 3, r"(?:^|_)(?:e_?mail|email_address|mail|почта)(?:_|$)", r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", metadata_confidence=0.94),
    Detector("PHONE", "PII", 3, r"(?:phone|telephone|mobile|tel_number|телефон)", r"(?<!\w)(?:\+?\d[\d\s()\-]{8,}\d)", valid_phone, metadata_confidence=0.91),
    Detector("PASSPORT", "PII", 4, r"(?:passport|паспорт)", r"(?<!\d)\d{2}\s?\d{2}\s?\d{6}(?!\d)", metadata_confidence=0.94),
    Detector("SNILS", "PII", 4, r"(?:snils|снилс)", r"(?<!\d)\d{3}[ -]?\d{3}[ -]?\d{3}[ -]?\d{2}(?!\d)", valid_snils, metadata_confidence=0.95),
    Detector("INN", "PII", 3, r"(?:^|_)(?:inn|inn_number|инн)(?:_|$)", r"(?<!\d)\d{10}(?:\d{2})?(?!\d)", valid_inn, metadata_confidence=0.92),
    Detector("BANK_CARD", "FIN", 4, r"(?:card_number|card_pan|bank_card|номер_карты)", r"(?<!\d)[\d][\d ()-]{11,24}\d(?!\d)", valid_luhn, metadata_confidence=0.95),
    Detector("BANK_ACCOUNT", "FIN", 4, r"(?:bank_account|account_number|расчетный_счет|банковский_счет)", r"(?<!\d)\d{20}(?!\d)", metadata_confidence=0.92),
    Detector("PASSWORD", "AUTH", 4, r"(?:password|passwd|pwd_hash|парол)", r"(?:\$argon2(?:id|i|d)\$|\$2[aby]\$)", metadata_confidence=0.98),
    Detector("ACCESS_TOKEN", "AUTH", 4, r"(?:api_?key|access_?token|auth_?token|secret|токен|ключ_доступа)", r"(?:\bsk_(?:test|live)_[A-Za-z0-9_-]+\b|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b)", metadata_confidence=0.96),
    Detector("BIRTH_DATE", "PII", 3, r"(?:birth_?date|date_?of_?birth|дата_?рождения)", metadata_confidence=0.94),
    Detector("FULL_NAME", "PII", 3, r"(?:full_?name|customer_?name|client_?name|patient_?name|^fio$|_fio$|фио)", r"^[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?$", metadata_confidence=0.88),
    Detector("ADDRESS", "PII", 3, r"(?:^|_)(?:address|home_address|адрес)(?:_|$)", r"(?i)(?:\b(?:г|ул|улица|проспект|пр|д|дом)\.\s*\w+)", metadata_confidence=0.87),
    Detector("DIAGNOSIS", "PHI", 4, r"(?:diagnos|medical_history|заболеван|диагноз)", r"(?i)(?:\b[A-ZА-Я]\d{2}(?:\.\d+)?\b|диагноз|заболеван|гипертензи|диабет|астма)", metadata_confidence=0.95),
    Detector("MEDICAL_INFO", "PHI", 4, r"(?:medical|health|anamnesis|analysis_result|медицин|анализ|жалоб|лечени)", r"(?i)(?:диагноз|температур|давлени|глюкоз|ингалятор|кардиолог|обследован|показани[ия] для лечения)", metadata_confidence=0.91),
    Detector("FINANCIAL_VALUE", "FIN", 2, r"(?:salary|income|payment_amount|transaction_amount|доход|зарплат|сумма_оплаты)", metadata_confidence=0.8),
    Detector("COMMERCIAL", "COMMERCIAL", 3, r"(?:trade_secret|commercial|internal_only|коммерческ|секрет)", metadata_confidence=0.85),
)


def detect_column(column_name: str, values: list[Any], table_name: str = "", data_type: str = "text") -> list[Detection]:
    prepared = [(index, str(value).strip()) for index, value in enumerate(values, 1) if value is not None and str(value).strip()]
    organizational_column = re.search(
        r"(?:^|_)(?:department|dept|unit|отдел|подраздел)(?:_|$)", column_name.lower()
    ) is not None
    findings: list[Detection] = []
    for detector in DETECTORS:
        name_match = detector.matches_name(column_name)
        matched_rows: list[int] = []
        if detector.value_pattern:
            pattern = re.compile(detector.value_pattern)
            for row_number, value in prepared:
                if len(value) > 20_000:
                    value = value[:20_000]
                if pattern.search(value) and (detector.validator is None or detector.validator(value)):
                    matched_rows.append(row_number)
        sample_rows = len(prepared)
        matched = len(matched_rows)
        ratio = matched / sample_rows if sample_rows else 0.0
        if name_match:
            confidence = max(
                detector.metadata_confidence,
                min(0.99, 0.55 + ratio * 0.4 + (0.04 if matched and detector.validator else 0.0)),
            )
            reason = "Совпадение имени столбца"
            if matched:
                reason += f"; совпавших значений: {matched} из {sample_rows}"
        elif (
            matched
            and ratio >= detector.content_threshold
            and not (organizational_column and detector.sensitivity_code == "PHI")
        ):
            confidence = min(
                0.98,
                0.45 + ratio * 0.5 + (0.08 if detector.validator else 0.0),
            )
            reason = f"Совпадения в содержимом: {matched} из {sample_rows}"
        else:
            continue
        findings.append(
            Detection(
                detector_code=detector.code,
                sensitivity_code=detector.sensitivity_code,
                level=detector.level,
                confidence=round(confidence, 3),
                match_ratio=round(ratio, 3),
                matched_rows=matched,
                sample_rows=sample_rows,
                reason=reason,
                row_numbers=matched_rows[:20],
            )
        )
    ml_result = ml_detection(column_name, values, table_name, data_type)
    if ml_result is not None:
        findings.append(ml_result)
    return sorted(findings, key=lambda item: (item.confidence, item.level), reverse=True)
