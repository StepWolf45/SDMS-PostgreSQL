import argparse
import json
from pathlib import Path

from evaluate_shared import classification_metrics
from inference import MlDetector
from offline_model import LABELS, OfflineTfidfClassifier

ROOT = Path(__file__).resolve().parents[1]


def load_rows(split):
    path = ROOT / "ml" / "data" / f"postgres_{split}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def metrics(y_true, y_pred):
    result = classification_metrics(y_true, y_pred, LABELS)
    present = [label for label in LABELS if label in y_true]
    result["macro_f1_present"] = sum(
        result["per_label"][label]["f1"] for label in present
    ) / len(present)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("all", "train", "validation", "test"), default="all")
    parser.add_argument("--transformer", action="store_true")
    parser.add_argument("--tfidf-dir", default="ml/artifacts/offline-softmax-v1")
    parser.add_argument("--transformer-dir")
    parser.add_argument("--report", default="postgres_baseline.json")
    args = parser.parse_args()
    rows = load_rows(args.split)
    y_true = [row["label"] for row in rows]
    models = {"tfidf": OfflineTfidfClassifier.load(ROOT / args.tfidf_dir)}
    if args.transformer:
        models["transformer"] = MlDetector(args.transformer_dir)
    report = {"split": args.split, "examples": len(rows), "models": {}}
    for name, model in models.items():
        predictions = [model.predict(row["text"]) for row in rows]
        y_pred = [prediction.label for prediction in predictions]
        result = metrics(y_true, y_pred)
        errors = [
            {
                "example_id": row["example_id"],
                "expected": row["label"],
                "predicted": prediction.label,
                "confidence": round(prediction.confidence, 6),
            }
            for row, prediction in zip(rows, predictions)
            if row["label"] != prediction.label
        ]
        report["models"][name] = {"metrics": result, "errors": errors}
        print(json.dumps({
            "model": name,
            "split": args.split,
            "accuracy": round(result["accuracy"], 6),
            "macro_f1_present": round(result["macro_f1_present"], 6),
            "errors": len(errors),
        }, ensure_ascii=False))
        for error in errors:
            print(error)
    output = ROOT / "ml" / "reports" / args.report
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
