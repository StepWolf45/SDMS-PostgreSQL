import json
from pathlib import Path

from evaluate_shared import classification_metrics
from inference import MlDetector

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]


def main():
    detector = MlDetector()
    rows = [json.loads(line) for line in (ROOT / "ml" / "data" / "hard_test.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    y_true = [row["label"] for row in rows]
    y_pred = [detector.predict(row["text"]).label for row in rows]
    metrics = classification_metrics(y_true, y_pred, LABELS)
    output = ROOT / "ml" / "reports"
    output.mkdir(parents=True, exist_ok=True)
    (output / "transformer_hard_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"accuracy": metrics["accuracy"], "macro_f1": metrics["macro_f1"]}, indent=2))


if __name__ == "__main__":
    main()
