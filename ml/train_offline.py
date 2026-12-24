import json
import os
from pathlib import Path

from offline_model import LABELS, OfflineTfidfClassifier

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / os.getenv("SDMS_OFFLINE_ARTIFACT_DIR", "ml/artifacts/offline-softmax-v1")
MODEL_VERSION = os.getenv("SDMS_OFFLINE_MODEL_VERSION", "offline-tfidf-softmax-v1")
POSTGRES_WEIGHT = int(os.getenv("SDMS_POSTGRES_TRAIN_WEIGHT", "8"))


def load(split):
    rows = [
        json.loads(line)
        for line in (ROOT / "ml" / "data" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    auxiliary = ROOT / "ml" / "data" / f"hard_{split}.jsonl"
    if auxiliary.exists():
        rows.extend(
            json.loads(line)
            for line in auxiliary.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    postgres = ROOT / "ml" / "data" / f"postgres_{split}.jsonl"
    if split != "test" and postgres.exists():
        postgres_rows = [
            json.loads(line)
            for line in postgres.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        rows.extend(postgres_rows * (POSTGRES_WEIGHT if split == "train" else 1))
    return rows


def main():
    train_rows = load("train")
    validation_rows = load("validation")
    test_rows = load("test")
    model = OfflineTfidfClassifier(accept_threshold=0.8)
    training = model.train(
        [row["text"] for row in train_rows],
        [row["label"] for row in train_rows],
        [row["text"] for row in validation_rows],
        [row["label"] for row in validation_rows],
        epochs=25,
        batch_size=128,
        learning_rate=0.03,
        weight_decay=0.0001,
        seed=20261224,
    )
    validation_x = model.transform([row["text"] for row in validation_rows])
    test_x = model.transform([row["text"] for row in test_rows])
    validation_y = [LABELS.index(row["label"]) for row in validation_rows]
    test_y = [LABELS.index(row["label"]) for row in test_rows]
    uses_postgres = (ROOT / "ml" / "data" / "postgres_train.jsonl").exists()
    metrics = {
        "model": MODEL_VERSION,
        "algorithm": "TF-IDF word/character n-grams + multinomial logistic regression with Adam",
        "base_model": None,
        "dataset": "SDMS-RU-Synthetic-v1+DVD-Rental-v1" if uses_postgres else "SDMS-RU-Synthetic-v1",
        "best_epoch": training["best_epoch"],
        "vocabulary_size": len(model.vocabulary),
        "results": {
            "validation": model.evaluate(validation_x, validation_y),
            "test": model.evaluate(test_x, test_y),
        },
        "training_history": training["history"],
    }
    metadata = {
        "model_type": MODEL_VERSION,
        "labels": LABELS,
        "accept_threshold": 0.8,
        "review_threshold": 0.65,
        "max_length": 96,
        "best_epoch": training["best_epoch"],
        "vocabulary_size": len(model.vocabulary),
        "training": "25 epochs, Adam, batch 128, learning rate 0.03, weight decay 0.0001",
        "synthetic_data_only": not uses_postgres,
    }
    model.save(ARTIFACT_DIR, metadata)
    report_dir = ROOT / "ml" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / os.getenv("SDMS_OFFLINE_REPORT", "offline_metrics.json")).write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "best_epoch": metrics["best_epoch"],
        "vocabulary_size": metrics["vocabulary_size"],
        "validation_accuracy": metrics["results"]["validation"]["accuracy"],
        "test_accuracy": metrics["results"]["test"]["accuracy"],
        "validation_macro_f1": metrics["results"]["validation"]["macro_f1"],
        "test_macro_f1": metrics["results"]["test"]["macro_f1"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
