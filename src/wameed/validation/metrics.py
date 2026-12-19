"""Traceable classification, detection and segmentation error accounting."""
from __future__ import annotations

import hashlib
import math
from typing import Sequence


class MetricsContractError(ValueError):
    """Raised when evaluation labels, predictions or identifiers are inconsistent."""


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def _validate_ids(sample_ids: Sequence[str]) -> list[str]:
    identifiers = list(sample_ids)
    if not identifiers or any(not isinstance(x, str) or not x.strip() for x in identifiers):
        raise MetricsContractError("sample_ids must be non-empty strings")
    if len(set(identifiers)) != len(identifiers):
        raise MetricsContractError("sample_ids must be unique")
    return identifiers


def classification_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    *,
    labels: Sequence[str],
    sample_ids: Sequence[str],
) -> dict:
    """Compute confusion matrix and one-vs-rest FP/FN, FPR and FNR per class."""
    truth = list(y_true)
    predictions = list(y_pred)
    names = list(labels)
    identifiers = _validate_ids(sample_ids)
    if not names or len(set(names)) != len(names) or any(
        not isinstance(x, str) or not x.strip() for x in names
    ):
        raise MetricsContractError("labels must be non-empty, unique strings")
    if not truth or len(truth) != len(predictions) or len(truth) != len(identifiers):
        raise MetricsContractError(
            "true labels, predictions and sample_ids must have equal non-zero lengths"
        )
    allowed = set(names)
    if any(value not in allowed for value in truth + predictions):
        raise MetricsContractError("true/predicted labels contain a value outside the declared label set")

    positions = {name: index for index, name in enumerate(names)}
    matrix = [[0 for _ in names] for _ in names]
    for actual, predicted in zip(truth, predictions):
        matrix[positions[actual]][positions[predicted]] += 1

    per_class = {}
    for name in names:
        tp = sum(1 for actual, predicted in zip(truth, predictions)
                 if actual == name and predicted == name)
        fp = sum(1 for actual, predicted in zip(truth, predictions)
                 if actual != name and predicted == name)
        fn = sum(1 for actual, predicted in zip(truth, predictions)
                 if actual == name and predicted != name)
        tn = len(truth) - tp - fp - fn
        precision = _ratio(tp, tp + fp)
        recall = _ratio(tp, tp + fn)
        per_class[name] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "support": tp + fn,
            "precision": precision,
            "recall": recall,
            "f1": _f1(precision, recall),
            "false_positive_rate": _ratio(fp, fp + tn),
            "false_negative_rate": _ratio(fn, fn + tp),
        }

    supported = [item["f1"] for item in per_class.values()
                 if item["support"] and item["f1"] is not None]
    correct = sum(matrix[index][index] for index in range(len(names)))
    return {
        "schema_version": "wameed.classification-metrics.v1",
        "sample_count": len(truth),
        "accuracy": correct / len(truth),
        "confusion_matrix": {"labels": names, "counts": matrix},
        "per_class": per_class,
        "macro_f1_supported_classes": (
            sum(supported) / len(supported) if supported else None
        ),
        "false_positives_total_one_vs_rest": sum(item["fp"] for item in per_class.values()),
        "false_negatives_total_one_vs_rest": sum(item["fn"] for item in per_class.values()),
        "sample_ids_sha256": hashlib.sha256(
            "\n".join(identifiers).encode("utf-8")
        ).hexdigest(),
        "interpretation": (
            "FP/FN and FPR/FNR are one-vs-rest per class. Multiclass FP/FN totals "
            "count each class decision and may count one misclassification more than once."
        ),
    }


def classification_calibration_metrics(
    y_true: Sequence[str],
    probabilities,
    *,
    labels: Sequence[str],
    sample_ids: Sequence[str],
    bins: int = 15,
) -> dict:
    """Compute multiclass Brier score, confidence ECE and top-label accuracy.

    Probabilities must be finite, in [0,1], and sum to one per sample.
    """
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover
        raise ImportError("probability calibration metrics require NumPy") from exc
    names = list(labels)
    identifiers = _validate_ids(sample_ids)
    values = np.asarray(probabilities, dtype=np.float64)
    truth = list(y_true)
    if bins < 1 or not names or len(set(names)) != len(names):
        raise MetricsContractError("labels must be unique and bins must be positive")
    if values.shape != (len(truth), len(names)) or len(truth) != len(identifiers):
        raise MetricsContractError("probability shape must be (samples, labels)")
    if not np.isfinite(values).all() or (values < 0).any() or (values > 1).any():
        raise MetricsContractError("probabilities must be finite values in [0,1]")
    if not np.allclose(values.sum(axis=1), 1.0, atol=1e-5):
        raise MetricsContractError("each probability row must sum to one")
    positions = {name: index for index, name in enumerate(names)}
    if any(value not in positions for value in truth):
        raise MetricsContractError("true labels contain a value outside the declared label set")
    target = np.zeros_like(values)
    for row, label in enumerate(truth):
        target[row, positions[label]] = 1.0
    predicted_indices = values.argmax(axis=1)
    confidence = values.max(axis=1)
    correct = (predicted_indices == np.asarray([positions[x] for x in truth])).astype(float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    bin_rows = []
    for index in range(bins):
        mask = (confidence >= edges[index]) & (
            confidence <= edges[index + 1] if index == bins - 1 else confidence < edges[index + 1]
        )
        count = int(mask.sum())
        if count:
            mean_confidence = float(confidence[mask].mean())
            accuracy = float(correct[mask].mean())
            ece += count / len(truth) * abs(accuracy - mean_confidence)
        else:
            mean_confidence = None
            accuracy = None
        bin_rows.append({
            "lower": float(edges[index]),
            "upper": float(edges[index + 1]),
            "count": count,
            "mean_confidence": mean_confidence,
            "accuracy": accuracy,
        })
    return {
        "schema_version": "wameed.classification-calibration.v1",
        "sample_count": len(truth),
        "multiclass_brier_score": float(np.mean(np.sum((values - target) ** 2, axis=1))),
        "top_label_expected_calibration_error": float(ece),
        "top_label_accuracy": float(correct.mean()),
        "bins": bin_rows,
        "sample_ids_sha256": hashlib.sha256(
            "\n".join(identifiers).encode("utf-8")
        ).hexdigest(),
    }


def _box_iou(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != 4 or len(right) != 4:
        raise MetricsContractError("boxes must be [x_min,y_min,x_max,y_max]")
    ax0, ay0, ax1, ay1 = map(float, left)
    bx0, by0, bx1, by1 = map(float, right)
    if not all(math.isfinite(x) for x in (ax0, ay0, ax1, ay1, bx0, by0, bx1, by1)):
        raise MetricsContractError("box coordinates must be finite")
    if ax1 <= ax0 or ay1 <= ay0 or bx1 <= bx0 or by1 <= by0:
        raise MetricsContractError("box coordinates must have positive width and height")
    intersection = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(
        0.0, min(ay1, by1) - max(ay0, by0)
    )
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - intersection
    return intersection / union if union > 0 else 0.0


def _match_image_boxes(ground_truth, predictions, confidences, iou_threshold):
    truth = list(ground_truth)
    predicted = list(predictions)
    scores = list(confidences) if confidences is not None else [1.0] * len(predicted)
    if len(scores) != len(predicted) or any(
        not math.isfinite(float(score)) or not 0 <= float(score) <= 1 for score in scores
    ):
        raise MetricsContractError("confidence scores must match predictions and be in [0,1]")
    for box in truth + predicted:
        if len(box) != 4:
            raise MetricsContractError("each box must contain four coordinates")
        _box_iou(box, box)
    used: set[int] = set()
    tp = 0
    fp = 0
    for pred_index in sorted(range(len(predicted)), key=lambda i: float(scores[i]), reverse=True):
        candidates = [
            (_box_iou(predicted[pred_index], target), target_index)
            for target_index, target in enumerate(truth)
            if target_index not in used
        ]
        best_iou, best_index = max(candidates, default=(0.0, -1))
        if best_iou >= iou_threshold:
            tp += 1
            used.add(best_index)
        else:
            fp += 1
    return tp, fp, len(truth) - tp


def binary_detection_metrics(
    ground_truth: Sequence[Sequence[float]],
    predictions: Sequence[Sequence[float]],
    *,
    iou_threshold: float = 0.5,
    confidences: Sequence[float] | None = None,
    image_count: int = 1,
) -> dict:
    """Greedy one-to-one IoU summary for one image (not AP/mAP)."""
    if not 0 < iou_threshold <= 1 or image_count < 1:
        raise MetricsContractError("IoU threshold must be in (0,1] and image_count positive")
    tp, fp, fn = _match_image_boxes(
        ground_truth, predictions, confidences, iou_threshold
    )
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    return {
        "schema_version": "wameed.detection-metrics.v1",
        "iou_threshold": float(iou_threshold),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "false_positives_per_image": fp / image_count,
        "miss_rate": _ratio(fn, tp + fn),
        "interpretation": "Single-image greedy IoU summary; not COCO AP or a substitute for per-class AP.",
    }


def detection_dataset_metrics(
    samples: Sequence[dict],
    *,
    iou_threshold: float = 0.5,
) -> dict:
    """Aggregate per-image IoU matches without matching boxes across different images."""
    if not samples:
        raise MetricsContractError("detection samples cannot be empty")
    identifiers = _validate_ids([str(item.get("sample_id", "")) for item in samples])
    counts = {"tp": 0, "fp": 0, "fn": 0}
    per_image = []
    for item in samples:
        tp, fp, fn = _match_image_boxes(
            item.get("ground_truth_boxes", []),
            item.get("predicted_boxes", []),
            item.get("confidences"),
            iou_threshold,
        )
        counts["tp"] += tp
        counts["fp"] += fp
        counts["fn"] += fn
        per_image.append({"sample_id": item["sample_id"], "tp": tp, "fp": fp, "fn": fn})
    precision = _ratio(counts["tp"], counts["tp"] + counts["fp"])
    recall = _ratio(counts["tp"], counts["tp"] + counts["fn"])
    return {
        "schema_version": "wameed.detection-dataset-metrics.v1",
        **counts,
        "image_count": len(identifiers),
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "false_positives_per_image": counts["fp"] / len(identifiers),
        "miss_rate": _ratio(counts["fn"], counts["tp"] + counts["fn"]),
        "per_image": per_image,
        "interpretation": "One fixed IoU operating point; class-wise AP/mAP must be reported separately.",
    }


def binary_segmentation_metrics(ground_truth, prediction) -> dict:
    """Pixel-level binary segmentation counts and false-positive/negative rates."""
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover
        raise ImportError("segmentation metrics require NumPy") from exc
    actual = np.asarray(ground_truth, dtype=bool)
    predicted = np.asarray(prediction, dtype=bool)
    if actual.shape != predicted.shape or actual.size == 0:
        raise MetricsContractError("ground-truth and predicted masks must have equal non-empty shapes")
    tp = int(np.logical_and(actual, predicted).sum())
    fp = int(np.logical_and(~actual, predicted).sum())
    fn = int(np.logical_and(actual, ~predicted).sum())
    tn = int(np.logical_and(~actual, ~predicted).sum())
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    return {
        "schema_version": "wameed.segmentation-metrics.v1",
        "shape": list(actual.shape),
        "pixels": int(actual.size),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1_dice": _ratio(2 * tp, 2 * tp + fp + fn),
        "iou": _ratio(tp, tp + fp + fn),
        "false_positive_rate": _ratio(fp, fp + tn),
        "false_negative_rate": _ratio(fn, fn + tp),
    }


def evaluate_prediction_manifest(payload: dict) -> dict:
    """Validate a classification prediction manifest and score its held-out test split."""
    if not isinstance(payload, dict) or payload.get("schema_version") != "wameed.predictions.v1":
        raise MetricsContractError("unsupported prediction manifest schema")
    required = (
        "task", "model_id", "checkpoint_sha256", "dataset_id",
        "dataset_manifest_sha256", "split_manifest_sha256", "labels", "samples",
    )
    missing = [name for name in required if name not in payload]
    if missing:
        raise MetricsContractError(f"prediction manifest missing fields: {missing}")
    if payload["task"] != "classification":
        raise MetricsContractError("evaluate_prediction_manifest supports classification manifests")
    for name in ("checkpoint_sha256", "dataset_manifest_sha256", "split_manifest_sha256"):
        value = payload[name]
        if not isinstance(value, str) or len(value) != 64 or any(
            char not in "0123456789abcdef" for char in value.lower()
        ):
            raise MetricsContractError(f"{name} must be a 64-character SHA-256 digest")
    samples = payload["samples"]
    if not isinstance(samples, list) or not samples:
        raise MetricsContractError("prediction manifest samples must be a non-empty list")
    sample_ids = []
    group_splits: dict[str, set[str]] = {}
    test_truth, test_predictions, test_ids = [], [], []
    for row in samples:
        if not isinstance(row, dict):
            raise MetricsContractError("each prediction sample must be an object")
        sample_id = row.get("sample_id")
        specimen_id = row.get("specimen_id")
        split = row.get("split")
        if not isinstance(sample_id, str) or not sample_id.strip():
            raise MetricsContractError("each sample requires a non-empty sample_id")
        if not isinstance(specimen_id, str) or not specimen_id.strip():
            raise MetricsContractError("each sample requires a specimen_id for group leakage checks")
        if split not in {"train", "validation", "test", "ood"}:
            raise MetricsContractError(f"unsupported sample split: {split}")
        sample_ids.append(sample_id)
        group_splits.setdefault(specimen_id, set()).add(split)
        if split == "test":
            if "y_true" not in row or "y_pred" not in row:
                raise MetricsContractError("test samples require y_true and y_pred")
            test_truth.append(row["y_true"])
            test_predictions.append(row["y_pred"])
            test_ids.append(sample_id)
    if len(set(sample_ids)) != len(sample_ids):
        raise MetricsContractError("sample_id values must be globally unique across splits")
    leaked = sorted(group for group, splits in group_splits.items() if len(splits) > 1)
    if leaked:
        raise MetricsContractError(f"specimen groups cross split boundaries: {leaked[:5]}")
    if not test_ids:
        raise MetricsContractError("prediction manifest has no held-out test samples")
    result = classification_metrics(
        test_truth, test_predictions, labels=payload["labels"], sample_ids=test_ids
    )
    return {
        "schema_version": "wameed.test-evaluation.v1",
        "task": payload["task"],
        "model_id": payload["model_id"],
        "checkpoint_sha256": payload["checkpoint_sha256"],
        "dataset_id": payload["dataset_id"],
        "dataset_manifest_sha256": payload["dataset_manifest_sha256"],
        "split_manifest_sha256": payload["split_manifest_sha256"],
        "test": result,
        "training_validation_and_ood_samples_excluded": len(samples) - len(test_ids),
        "claim_limit": (
            "Metrics describe only the listed held-out specimens. They do not imply "
            "generalization beyond the dataset sampling frame or an external site."
        ),
    }
