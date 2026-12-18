"""Validation-only confidence calibration and ordinal classification metrics."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from sklearn.metrics import (
    balanced_accuracy_score, classification_report, cohen_kappa_score,
    confusion_matrix, f1_score, mean_absolute_error, mean_squared_error,
)

from .data import SEVERITY_LEVELS


def softmax(logits: np.ndarray) -> np.ndarray:
    values = np.asarray(logits, dtype=np.float64)
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError("logits must be a finite 2D matrix")
    shifted = values - values.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def fit_temperature(logits: np.ndarray, targets: np.ndarray) -> float:
    """Fit scalar temperature to validation logits only using deterministic NLL grid."""
    values = np.asarray(logits, dtype=np.float64)
    y = np.asarray(targets, dtype=np.int64)
    if values.ndim != 2 or values.shape[0] != len(y) or len(y) == 0:
        raise ValueError("logits and targets must have matching non-empty rows")
    if not np.isfinite(values).all() or np.any(y < 0) or np.any(y >= values.shape[1]):
        raise ValueError("invalid calibration logits or target indices")
    candidates = np.exp(np.linspace(math.log(0.05), math.log(20.0), 241))
    best_t, best_nll = 1.0, float("inf")
    rows = np.arange(len(y))
    for temperature in candidates:
        probs = softmax(values / temperature)
        nll = -float(np.log(np.clip(probs[rows, y], 1e-12, 1.0)).mean())
        if nll < best_nll:
            best_nll, best_t = nll, float(temperature)
    return best_t


def expected_calibration_error(probabilities: np.ndarray, targets: np.ndarray, bins: int = 15) -> float:
    probs = np.asarray(probabilities, dtype=np.float64)
    y = np.asarray(targets, dtype=np.int64)
    if probs.ndim != 2 or probs.shape[0] != len(y) or len(y) == 0:
        raise ValueError("probabilities and targets must have matching non-empty rows")
    if bins < 2 or not np.isfinite(probs).all():
        raise ValueError("invalid probabilities or bin count")
    confidence = probs.max(axis=1)
    correct = (probs.argmax(axis=1) == y).astype(np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    for index in range(bins):
        selected = (confidence > edges[index]) & (confidence <= edges[index + 1])
        if index == 0:
            selected |= confidence == 0.0
        if selected.any():
            gap = abs(float(correct[selected].mean()) - float(confidence[selected].mean()))
            ece += float(selected.mean()) * gap
    return float(ece)


def multiclass_brier_score(probabilities: np.ndarray, targets: np.ndarray) -> float:
    probs = np.asarray(probabilities, dtype=np.float64)
    y = np.asarray(targets, dtype=np.int64)
    if probs.ndim != 2 or probs.shape[0] != len(y) or len(y) == 0:
        raise ValueError("probabilities and targets must have matching non-empty rows")
    if np.any(y < 0) or np.any(y >= probs.shape[1]):
        raise ValueError("target indices are outside the probability columns")
    one_hot = np.eye(probs.shape[1], dtype=np.float64)[y]
    return float(np.square(probs - one_hot).sum(axis=1).mean())


def select_uncertainty_threshold(confidence: np.ndarray, min_coverage: float = 0.80) -> float:
    """Choose the largest validation cutoff retaining at least min_coverage."""
    values = np.asarray(confidence, dtype=np.float64)
    if values.ndim != 1 or len(values) == 0 or not np.isfinite(values).all():
        raise ValueError("confidence must be a finite non-empty vector")
    if not 0.0 < min_coverage <= 1.0:
        raise ValueError("min_coverage must be in (0, 1]")
    required = max(1, int(math.ceil(min_coverage * len(values))))
    return float(np.sort(values)[::-1][required - 1])


def evaluate_probabilities(
    probabilities: np.ndarray, targets: np.ndarray, uncertainty_threshold: float,
    calibration_temperature: float, min_coverage_target: float = 0.80,
) -> dict[str, Any]:
    probs = np.asarray(probabilities, dtype=np.float64)
    y = np.asarray(targets, dtype=np.int64)
    n_classes = len(SEVERITY_LEVELS)
    if probs.shape != (len(y), n_classes) or len(y) == 0:
        raise ValueError(f"probabilities must have shape (N, {n_classes})")
    if np.any(y < 0) or np.any(y >= n_classes):
        raise ValueError("target indices are outside the supported ordinal range")
    if not np.isfinite(probs).all() or np.any(probs < 0):
        raise ValueError("probabilities must be finite and non-negative")
    if not np.allclose(probs.sum(axis=1), 1.0, atol=1e-5):
        raise ValueError("each probability row must sum to 1")

    predicted = probs.argmax(axis=1)
    confidence = probs.max(axis=1)
    levels = np.asarray(SEVERITY_LEVELS, dtype=np.float64)
    expected_severity = probs @ levels
    actual_severity = levels[y]
    class_names = ["0.00", "0.33", "0.67", "1.00"]
    report = classification_report(
        y, predicted, labels=list(range(n_classes)), target_names=class_names,
        output_dict=True, zero_division=0,
    )
    accepted = confidence >= float(uncertainty_threshold)
    selective = {
        "coverage": float(accepted.mean()),
        "accepted_count": int(accepted.sum()),
        "uncertain_count": int((~accepted).sum()),
        "selective_accuracy": float((predicted[accepted] == y[accepted]).mean()) if accepted.any() else None,
        "selective_macro_f1": float(f1_score(y[accepted], predicted[accepted], average="macro", zero_division=0)) if accepted.any() else None,
    }
    try:
        qwk = float(cohen_kappa_score(y, predicted, labels=list(range(n_classes)), weights="quadratic"))
        if not np.isfinite(qwk):
            qwk = None
    except Exception:
        qwk = None
    return {
        "n_samples": int(len(y)), "class_order": class_names,
        "accuracy": float((predicted == y).mean()),
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)),
        "macro_f1": float(f1_score(y, predicted, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y, predicted, average="weighted", zero_division=0)),
        "confusion_matrix": confusion_matrix(y, predicted, labels=list(range(n_classes))).tolist(),
        "per_class": {name: report[name] for name in class_names},
        "ordinal_severity_mae": float(mean_absolute_error(actual_severity, expected_severity)),
        "ordinal_severity_rmse": float(np.sqrt(mean_squared_error(actual_severity, expected_severity))),
        "quadratic_weighted_kappa": qwk,
        "ece_15_bins": expected_calibration_error(probs, y, bins=15),
        "multiclass_brier_score": multiclass_brier_score(probs, y),
        "calibration": {
            "method": "scalar temperature scaling fitted on validation only",
            "temperature": float(calibration_temperature),
            "uncertainty_threshold": float(uncertainty_threshold),
            "threshold_source": f"validation confidence; min coverage target={min_coverage_target:.3f}",
        },
        "selective": selective,
    }


def calibrate_probabilities(logits_or_log_probs: np.ndarray, temperature: float) -> np.ndarray:
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be a positive finite number")
    return softmax(np.asarray(logits_or_log_probs, dtype=np.float64) / temperature)
