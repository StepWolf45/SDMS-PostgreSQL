import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TOKEN_PATTERN = re.compile(r"[A-Za-zА-Яа-яЁё0-9_@$./:+-]+", re.UNICODE)
LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]


def serialize_ml_value(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary:{len(value)} bytes>"
    if hasattr(value, "isoformat"):
        text = value.isoformat()
    elif isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False, default=str)
    else:
        text = str(value)
    return " ".join(text.split())[:500]


@dataclass(frozen=True)
class PureMlPrediction:
    label: str
    confidence: float
    probabilities: dict[str, float]
    needs_review: bool


class PurePythonMlDetector:
    def __init__(self, artifact):
        self.vocabulary = artifact["vocabulary"]
        self.idf = artifact["idf"]
        self.weights = artifact["weights"]
        self.bias = artifact["bias"]
        self.accept_threshold = artifact.get("accept_threshold", 0.8)
        self.indices = {feature: index for index, feature in enumerate(self.vocabulary)}

    @classmethod
    def load(cls, directory):
        path = Path(directory) / "inference_model.json"
        return cls(json.loads(path.read_text(encoding="utf-8")))

    @staticmethod
    def ngrams(text):
        normalized = text.lower()
        tokens = TOKEN_PATTERN.findall(normalized)
        features = [f"w:{token}" for token in tokens]
        features.extend(f"b:{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1))
        compact = re.sub(r"\s+", " ", normalized)
        for size in (3, 4, 5):
            features.extend(f"c{size}:{compact[i:i+size]}" for i in range(max(0, len(compact) - size + 1)))
        return features

    def transform(self, text):
        counts = Counter(self.ngrams(text))
        vector = [0.0] * len(self.vocabulary)
        for feature, count in counts.items():
            index = self.indices.get(feature)
            if index is not None:
                vector[index] = count
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm * self.idf[index] for index, value in enumerate(vector)]
        return vector

    def predict(self, text):
        vector = self.transform(text)
        logits = [
            self.bias[0][label_index]
            + sum(value * self.weights[feature_index][label_index] for feature_index, value in enumerate(vector))
            for label_index in range(len(LABELS))
        ]
        maximum = max(logits)
        exponents = [math.exp(value - maximum) for value in logits]
        total = sum(exponents)
        probabilities = [value / total for value in exponents]
        index = max(range(len(probabilities)), key=lambda item: probabilities[item])
        confidence = probabilities[index]
        return PureMlPrediction(
            label=LABELS[index],
            confidence=confidence,
            probabilities={label: probabilities[i] for i, label in enumerate(LABELS)},
            needs_review=confidence < self.accept_threshold,
        )
