import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TOKEN_PATTERN = re.compile(r"[A-Za-zА-Яа-яЁё0-9_@$./:+-]+", re.UNICODE)
LABELS = ["PII", "PHI", "FIN", "AUTH", "NOT_SENSITIVE"]


@dataclass(frozen=True)
class OfflinePrediction:
    label: str
    confidence: float
    probabilities: dict[str, float]
    needs_review: bool


class OfflineTfidfClassifier:
    def __init__(self, labels=None, accept_threshold=0.8):
        self.labels = labels or LABELS
        self.accept_threshold = accept_threshold
        self.vocabulary = {}
        self.idf = None
        self.weights = None
        self.bias = None

    @staticmethod
    def ngrams(text):
        normalized = text.lower()
        tokens = TOKEN_PATTERN.findall(normalized)
        features = []
        features.extend(f"w:{token}" for token in tokens)
        features.extend(f"b:{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1))
        compact = re.sub(r"\s+", " ", normalized)
        for size in (3, 4, 5):
            features.extend(f"c{size}:{compact[i:i+size]}" for i in range(max(0, len(compact) - size + 1)))
        return features

    def fit_vocabulary(self, texts, max_features=4000):
        document_frequency = Counter()
        for text in texts:
            document_frequency.update(set(self.ngrams(text)))
        most_common = sorted(
            document_frequency.items(), key=lambda item: (-item[1], item[0])
        )[:max_features]
        self.vocabulary = {feature: index for index, (feature, _) in enumerate(most_common)}
        document_count = len(texts)
        self.idf = np.array(
            [np.log((1 + document_count) / (1 + document_frequency[feature])) + 1 for feature, _ in most_common],
            dtype=np.float32,
        )

    def transform(self, texts):
        if not self.vocabulary:
            raise RuntimeError("Vocabulary is not fitted")
        matrix = np.zeros((len(texts), len(self.vocabulary)), dtype=np.float32)
        for row_index, text in enumerate(texts):
            counts = Counter(self.ngrams(text))
            for feature, count in counts.items():
                column = self.vocabulary.get(feature)
                if column is not None:
                    matrix[row_index, column] = count
            norm = np.linalg.norm(matrix[row_index])
            if norm:
                matrix[row_index] = matrix[row_index] / norm * self.idf
        return matrix

    @staticmethod
    def softmax(logits):
        shifted = logits - logits.max(axis=1, keepdims=True)
        exp = np.exp(shifted)
        return exp / exp.sum(axis=1, keepdims=True)

    def train(self, texts, labels, validation_texts, validation_labels, *, epochs=30, batch_size=128, learning_rate=0.03, weight_decay=0.0001, seed=42, report_every=1):
        self.fit_vocabulary(texts)
        x = self.transform(texts).astype(np.float32)
        y = np.zeros((len(labels), len(self.labels)), dtype=np.float32)
        label_to_id = {label: index for index, label in enumerate(self.labels)}
        for index, label in enumerate(labels):
            y[index, label_to_id[label]] = 1.0
        validation_x = self.transform(validation_texts).astype(np.float32)
        validation_y = np.array([label_to_id[label] for label in validation_labels])
        self.weights = np.zeros((x.shape[1], len(self.labels)), dtype=np.float32)
        self.bias = np.zeros((1, len(self.labels)), dtype=np.float32)
        rng = np.random.default_rng(seed)
        m_w = np.zeros_like(self.weights)
        v_w = np.zeros_like(self.weights)
        m_b = np.zeros_like(self.bias)
        v_b = np.zeros_like(self.bias)
        step = 0
        best = {"macro_f1": -1.0}
        history = []
        for epoch in range(1, epochs + 1):
            order = rng.permutation(len(x))
            for start in range(0, len(x), batch_size):
                indices = order[start:start + batch_size]
                batch_x = x[indices]
                batch_y = y[indices]
                step += 1
                logits = batch_x @ self.weights + self.bias
                probabilities = self.softmax(logits)
                error = (probabilities - batch_y) / len(indices)
                grad_w = batch_x.T @ error + weight_decay * self.weights
                grad_b = error.sum(axis=0, keepdims=True)
                m_w = 0.9 * m_w + 0.1 * grad_w
                v_w = 0.999 * v_w + 0.001 * (grad_w ** 2)
                m_b = 0.9 * m_b + 0.1 * grad_b
                v_b = 0.999 * v_b + 0.001 * (grad_b ** 2)
                corrected_w = m_w / (1 - 0.9 ** step)
                corrected_v_w = v_w / (1 - 0.999 ** step)
                corrected_b = m_b / (1 - 0.9 ** step)
                corrected_v_b = v_b / (1 - 0.999 ** step)
                self.weights -= learning_rate * corrected_w / (np.sqrt(corrected_v_w) + 1e-8)
                self.bias -= learning_rate * corrected_b / (np.sqrt(corrected_v_b) + 1e-8)
            if epoch % report_every == 0 or epoch == epochs:
                metrics = self.evaluate(validation_x, validation_y)
                history.append({"epoch": epoch, "validation": metrics})
                if metrics["macro_f1"] > best["macro_f1"]:
                    best = {
                        "macro_f1": metrics["macro_f1"],
                        "weights": self.weights.copy(),
                        "bias": self.bias.copy(),
                        "epoch": epoch,
                    }
        self.weights = best["weights"]
        self.bias = best["bias"]
        return {"best_epoch": best["epoch"], "history": history}

    def predict_proba(self, texts):
        logits = self.transform(texts) @ self.weights + self.bias
        return self.softmax(logits)

    def evaluate(self, x, y):
        predictions = self.softmax(x @ self.weights + self.bias).argmax(axis=1)
        from evaluate_shared import classification_metrics
        true_labels = [self.labels[int(index)] for index in y]
        predicted_labels = [self.labels[int(index)] for index in predictions]
        return classification_metrics(true_labels, predicted_labels, self.labels)

    def predict(self, text):
        probabilities = self.predict_proba([text])[0]
        index = int(np.argmax(probabilities))
        confidence = float(probabilities[index])
        return OfflinePrediction(
            label=self.labels[index],
            confidence=confidence,
            probabilities={label: float(probabilities[i]) for i, label in enumerate(self.labels)},
            needs_review=confidence < self.accept_threshold,
        )

    def save(self, directory, metadata):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        vocabulary = np.array(list(self.vocabulary.keys()), dtype=str)
        np.savez_compressed(
            directory / "model.npz",
            vocabulary=vocabulary,
            idf=self.idf,
            weights=self.weights,
            bias=self.bias,
        )
        inference_artifact = {
            "vocabulary": list(self.vocabulary.keys()),
            "idf": self.idf.tolist(),
            "weights": self.weights.tolist(),
            "bias": self.bias.tolist(),
            "accept_threshold": self.accept_threshold,
        }
        (directory / "inference_model.json").write_text(
            json.dumps(inference_artifact, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        (directory / "model.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    @classmethod
    def load(cls, directory, accept_threshold=0.8):
        directory = Path(directory)
        artifact = np.load(directory / "model.npz", allow_pickle=False)
        instance = cls(accept_threshold=accept_threshold)
        instance.vocabulary = {feature: index for index, feature in enumerate(artifact["vocabulary"].tolist())}
        instance.idf = artifact["idf"]
        instance.weights = artifact["weights"]
        instance.bias = artifact["bias"]
        return instance
