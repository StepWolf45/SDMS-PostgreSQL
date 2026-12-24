import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.discovery import detect_column
from evaluate_shared import classification_metrics

LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    rows = load_jsonl(ROOT / "ml" / "data" / "test.jsonl")
    y_true = [row["label"] for row in rows]
    y_pred = []
    for row in rows:
        findings = detect_column(row["column_name"], row["values"])
        y_pred.append(findings[0].sensitivity_code if findings else "NOT_SENSITIVE")
    report = classification_metrics(y_true, y_pred, LABELS)
    report["model"] = "deterministic-rules-v1"
    report["dataset"] = "SDMS-RU-Synthetic-v1/test"
    output = ROOT / "ml" / "reports"
    output.mkdir(parents=True, exist_ok=True)
    (output / "rule_baseline.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
