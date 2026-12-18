"""Binary semantic-segmentation metrics and validation threshold selection."""
from __future__ import annotations

import numpy as np


def _as_batch(array, name: str) -> np.ndarray:
    if hasattr(array, "detach"):
        array = array.detach().cpu().numpy()
    values = np.asarray(array, dtype=np.float64)
    if values.ndim == 4 and values.shape[1] == 1:
        values = values[:, 0]
    if values.ndim == 2:
        values = values[None, :, :]
    if values.ndim != 3 or values.size == 0:
        raise ValueError(f"{name} must have shape (N, H, W) or (N, 1, H, W)")
    if not np.isfinite(values).all():
        raise ValueError(f"{name} contains non-finite values")
    return values


def binary_segmentation_metrics(
    probabilities,
    targets,
    *,
    threshold: float = 0.5,
) -> dict[str, float | int]:
    """Compute global pixel metrics and equal-weight per-image Dice/IoU."""
    if not 0.0 < threshold < 1.0:
        raise ValueError("threshold must be strictly between zero and one")
    scores = _as_batch(probabilities, "probabilities")
    truth = _as_batch(targets, "targets")
    if scores.shape != truth.shape:
        raise ValueError(f"probability/target shapes differ: {scores.shape} != {truth.shape}")
    if np.any((scores < 0.0) | (scores > 1.0)):
        raise ValueError("probabilities must be in [0, 1]")
    if np.any((truth < 0.0) | (truth > 1.0)):
        raise ValueError("targets must be in [0, 1]")

    predicted = scores >= threshold
    actual = truth >= 0.5
    tp = int(np.count_nonzero(predicted & actual))
    fp = int(np.count_nonzero(predicted & ~actual))
    fn = int(np.count_nonzero(~predicted & actual))
    tn = int(np.count_nonzero(~predicted & ~actual))

    def divide(numerator: float, denominator: float) -> float:
        return float(numerator / denominator) if denominator else 1.0

    image_dice = []
    image_iou = []
    for pred_image, true_image in zip(predicted, actual):
        image_tp = int(np.count_nonzero(pred_image & true_image))
        image_fp = int(np.count_nonzero(pred_image & ~true_image))
        image_fn = int(np.count_nonzero(~pred_image & true_image))
        image_dice.append(divide(2 * image_tp, 2 * image_tp + image_fp + image_fn))
        image_iou.append(divide(image_tp, image_tp + image_fp + image_fn))

    return {
        "threshold": float(threshold),
        "n_images": int(len(scores)),
        "dice": divide(2 * tp, 2 * tp + fp + fn),
        "iou": divide(tp, tp + fp + fn),
        "precision": divide(tp, tp + fp),
        "recall": divide(tp, tp + fn),
        "specificity": divide(tn, tn + fp),
        "pixel_accuracy": divide(tp + tn, tp + tn + fp + fn),
        "macro_image_dice": float(np.mean(image_dice)),
        "macro_image_iou": float(np.mean(image_iou)),
        "foreground_pixels": int(np.count_nonzero(actual)),
        "predicted_foreground_pixels": int(np.count_nonzero(predicted)),
    }


def select_validation_threshold(
    probabilities,
    targets,
    *,
    candidates: tuple[float, ...] = (
        0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50,
        0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90,
    ),
) -> dict:
    """Select a threshold on validation masks only; ties prefer 0.5."""
    if not candidates or any(not 0.0 < value < 1.0 for value in candidates):
        raise ValueError("threshold candidates must be non-empty and lie in (0, 1)")
    records = [
        binary_segmentation_metrics(probabilities, targets, threshold=value)
        for value in candidates
    ]
    best = max(
        records,
        key=lambda record: (
            float(record["macro_image_dice"]),
            -abs(float(record["threshold"]) - 0.5),
        ),
    )
    return {
        "selected_threshold": float(best["threshold"]),
        "selection_metric": "validation_macro_image_dice",
        "test_used_for_selection": False,
        "candidate_results": records,
    }
