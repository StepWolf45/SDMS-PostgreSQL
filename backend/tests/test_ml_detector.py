from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.services.discovery import detect_column
from app.services.ml_inference import serialize_ml_value
from ml.offline_model import OfflineTfidfClassifier

MODEL_PATH = ROOT / "ml" / "artifacts" / "offline-softmax-v1"


def test_offline_model_prediction():
    model = OfflineTfidfClassifier.load(MODEL_PATH)
    assert model.predict("[COLUMN] email [VALUES] person@example.test").label == "PII"
    assert model.predict("[COLUMN] api_token [VALUES] sk_test_123456").label == "AUTH"
    assert model.predict("[COLUMN] department [VALUES] Кардиология").label == "NOT_SENSITIVE"


def test_ml_detection_is_optional():
    settings = get_settings()
    settings.ml_enabled = True
    settings.ml_model_path = str(MODEL_PATH)
    try:
        findings = detect_column("col_a", ["person@example.test"], "test_table")
        assert any(item.detector_code == "ML_TFIDF_V1" for item in findings)
        assert findings[0].sensitivity_code == "PII"
    finally:
        settings.ml_enabled = False


def test_ml_detection_receives_postgresql_type(monkeypatch):
    texts = []
    detector = SimpleNamespace(
        predict=lambda text: texts.append(text) or SimpleNamespace(label="NOT_SENSITIVE")
    )
    monkeypatch.setattr("app.services.discovery.get_ml_detector", lambda: detector)

    detect_column("release_year", [2006, 2007, 2008, 2009], "film", "year")

    assert len(texts) == 1
    assert "[TYPE] year" in texts[0]
    assert "[VALUES] 2006 | 2007 | 2008" in texts[0]
    assert "2009" not in texts[0]


def test_ml_value_serialization():
    assert serialize_ml_value(b"abc") == "<binary:3 bytes>"
    assert serialize_ml_value(["A", "B"]) == '["A", "B"]'
