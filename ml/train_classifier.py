import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import numpy as np
from datasets import Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    Trainer,
    TrainingArguments,
)

from evaluate_shared import classification_metrics

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "ml" / "config.json").read_text(encoding="utf-8"))
LABELS = CONFIG["labels"]
LABEL_TO_ID = {label: index for index, label in enumerate(LABELS)}
ID_TO_LABEL = {index: label for label, index in LABEL_TO_ID.items()}


def load_dataset(split):
    rows = [json.loads(line) for line in (ROOT / "ml" / "data" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    auxiliary = ROOT / "ml" / "data" / f"hard_{split}.jsonl"
    if auxiliary.exists():
        rows.extend(json.loads(line) for line in auxiliary.read_text(encoding="utf-8").splitlines() if line.strip())
    postgres = ROOT / "ml" / "data" / f"postgres_{split}.jsonl"
    if split != "test" and postgres.exists():
        postgres_rows = [json.loads(line) for line in postgres.read_text(encoding="utf-8").splitlines() if line.strip()]
        weight = int(os.getenv("SDMS_POSTGRES_TRAIN_WEIGHT", "8")) if split == "train" else 1
        rows.extend(postgres_rows * weight)
    return Dataset.from_list(rows)


def main():
    model_name = os.getenv("SDMS_MODEL_NAME", CONFIG["model_name"])
    offline = os.getenv("SDMS_MODEL_OFFLINE", "0") == "1"
    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=offline)

    def tokenize(batch):
        return tokenizer(
            batch["text"],
            truncation=True,
            max_length=CONFIG["max_length"],
            padding="max_length",
        )

    datasets = {}
    for split in ("train", "validation", "test"):
        dataset = load_dataset(split)
        dataset = dataset.map(tokenize, batched=True)
        dataset = dataset.rename_column("label", "label_text")
        dataset = dataset.map(lambda row: {"label": LABEL_TO_ID[row["label_text"]]})
        datasets[split] = dataset

    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=len(LABELS),
        id2label=ID_TO_LABEL,
        label2id=LABEL_TO_ID,
        local_files_only=offline,
    )
    output_dir = Path(os.getenv("SDMS_TRANSFORMER_MODEL_DIR", CONFIG["model_dir"]))
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    def compute_metrics(eval_pred):
        logits, label_ids = eval_pred
        predictions = np.argmax(logits, axis=-1)
        y_true = [ID_TO_LABEL[int(value)] for value in label_ids]
        y_pred = [ID_TO_LABEL[int(value)] for value in predictions]
        result = classification_metrics(y_true, y_pred, LABELS)
        return {"accuracy": result["accuracy"], "macro_f1": result["macro_f1"]}

    arguments = TrainingArguments(
        output_dir=str(output_dir / "checkpoints"),
        num_train_epochs=int(os.getenv("SDMS_EPOCHS", CONFIG["epochs"])),
        learning_rate=float(os.getenv("SDMS_LEARNING_RATE", CONFIG["learning_rate"])),
        weight_decay=CONFIG["weight_decay"],
        per_device_train_batch_size=CONFIG["batch_size"],
        per_device_eval_batch_size=CONFIG["eval_batch_size"],
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_steps=50,
        load_best_model_at_end=True,
        metric_for_best_model="eval_macro_f1",
        greater_is_better=True,
        seed=CONFIG["seed"],
        use_cpu=True,
        report_to=[],
    )
    trainer = Trainer(
        model=model,
        args=arguments,
        train_dataset=datasets["train"],
        eval_dataset=datasets["validation"],
        compute_metrics=compute_metrics,
        processing_class=tokenizer,
    )
    resume_checkpoint = os.getenv("SDMS_RESUME_FROM_CHECKPOINT")
    if resume_checkpoint and resume_checkpoint.lower() in {"1", "true", "yes"}:
        resume_checkpoint = True
    trainer.train(resume_from_checkpoint=resume_checkpoint or None)
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    reports = {}
    for split in ("validation", "test"):
        prediction = trainer.predict(datasets[split])
        logits = prediction.predictions
        y_pred = [ID_TO_LABEL[int(value)] for value in np.argmax(logits, axis=-1)]
        y_true = [ID_TO_LABEL[int(value)] for value in prediction.label_ids]
        reports[split] = classification_metrics(y_true, y_pred, LABELS)
    uses_postgres = (ROOT / "ml" / "data" / "postgres_train.jsonl").exists()
    metrics = {
        "model": os.getenv("SDMS_MODEL_VERSION", CONFIG["model_version"]),
        "base_model": model_name,
        "dataset": "SDMS-RU-Synthetic-v1+DVD-Rental-v1" if uses_postgres else "SDMS-RU-Synthetic-v1",
        "config": CONFIG,
        "results": reports,
    }
    report_dir = ROOT / "ml" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / os.getenv("SDMS_TRAINING_REPORT", "metrics.json")).write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
