import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.discovery import detect_column
from evaluate_shared import classification_metrics
from offline_model import OfflineTfidfClassifier

LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]


def main():
    rows = [json.loads(line) for line in (ROOT / "ml" / "data" / "hard_test.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    model = OfflineTfidfClassifier.load(ROOT / "ml" / "artifacts" / "offline-softmax-v1")
    y_true = [row["label"] for row in rows]
    rule_pred = []
    ml_pred = []
    details = []
    for row in rows:
        findings = detect_column(row["column_name"], row["values"])
        rule_label = findings[0].sensitivity_code if findings else "NOT_SENSITIVE"
        ml_label = model.predict(row["text"]).label
        rule_pred.append(rule_label)
        ml_pred.append(ml_label)
        details.append({
            "example_id": row["example_id"],
            "column_name": row["column_name"],
            "actual": row["label"],
            "rules": rule_label,
            "offline_model": ml_label,
        })
    report = {
        "dataset": "hard_holdout",
        "rules": classification_metrics(y_true, rule_pred, LABELS),
        "offline_model": classification_metrics(y_true, ml_pred, LABELS),
        "details": details,
    }
    output = ROOT / "ml" / "reports"
    output.mkdir(parents=True, exist_ok=True)
    (output / "hard_metrics.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "rules_accuracy": report["rules"]["accuracy"],
        "rules_macro_f1": report["rules"]["macro_f1"],
        "offline_accuracy": report["offline_model"]["accuracy"],
        "offline_macro_f1": report["offline_model"]["macro_f1"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
