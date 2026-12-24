from collections import Counter


def confusion_matrix(y_true, y_pred, labels):
    return {
        actual: {predicted: 0 for predicted in labels}
        for actual in labels
    }


def classification_metrics(y_true, y_pred, labels):
    confusion = confusion_matrix(y_true, y_pred, labels)
    for actual, predicted in zip(y_true, y_pred):
        confusion[actual][predicted] += 1
    per_label = {}
    f1_values = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        support = tp + fn
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }
        f1_values.append(f1)
    correct = sum(confusion[label][label] for label in labels)
    return {
        "examples": len(y_true),
        "accuracy": correct / len(y_true) if y_true else 0.0,
        "macro_f1": sum(f1_values) / len(f1_values) if f1_values else 0.0,
        "per_label": per_label,
        "confusion_matrix": confusion,
        "label_distribution": dict(sorted(Counter(y_true).items())),
        "prediction_distribution": dict(sorted(Counter(y_pred).items())),
    }
