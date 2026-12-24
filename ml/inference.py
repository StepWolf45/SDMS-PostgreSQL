import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "ml" / "config.json").read_text(encoding="utf-8"))
LABELS = CONFIG["labels"]


@dataclass(frozen=True)
class MlPrediction:
    label: str
    confidence: float
    probabilities: dict[str, float]
    needs_review: bool


class MlDetector:
    def __init__(self, model_dir=None):
        configured_dir = Path(model_dir or CONFIG["model_dir"])
        self.model_dir = configured_dir if configured_dir.is_absolute() else ROOT / configured_dir
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_dir, local_files_only=True
        )
        self.model.eval()

    def predict(self, text):
        inputs = self.tokenizer(
            text,
            return_tensors="pt",
            truncation=True,
            max_length=CONFIG["max_length"],
        )
        with torch.no_grad():
            logits = self.model(**inputs).logits[0].numpy()
        probabilities = np.exp(logits - logits.max())
        probabilities = probabilities / probabilities.sum()
        index = int(np.argmax(probabilities))
        confidence = float(probabilities[index])
        return MlPrediction(
            label=LABELS[index],
            confidence=confidence,
            probabilities={label: float(probabilities[i]) for i, label in enumerate(LABELS)},
            needs_review=confidence < CONFIG["accept_threshold"],
        )
