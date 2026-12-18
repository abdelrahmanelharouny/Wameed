"""Validation-only OOD threshold calibration and held-out OOD evaluation."""
from __future__ import annotations

import math
from typing import Sequence


def _finite_scores(scores: Sequence[float], name: str) -> list[float]:
    values = [float(value) for value in scores]
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError(f"{name} must contain finite non-empty scores")
    return values


def calibrate_ood_threshold(
    in_distribution_validation_scores: Sequence[float],
    *,
    target_false_positive_rate: float = 0.05,
) -> dict:
    """Choose a high-score OOD cutoff using only in-distribution validation scores."""
    scores = _finite_scores(in_distribution_validation_scores, "validation scores")
    if not 0 < target_false_positive_rate < 1:
        raise ValueError("target_false_positive_rate must be between zero and one")
    ordered = sorted(scores)
    rank = max(0, math.ceil((1.0 - target_false_positive_rate) * len(ordered)) - 1)
    threshold = ordered[rank]
    false_alarms = sum(score > threshold for score in scores)
    return {
        "schema_version": "wameed.ood-threshold.v1",
        "threshold": threshold,
        "score_direction": "higher_is_more_ood",
        "target_false_positive_rate": float(target_false_positive_rate),
        "validation_sample_count": len(scores),
        "validation_false_alarms": false_alarms,
        "achieved_validation_false_positive_rate": false_alarms / len(scores),
        "calibration_split": "validation_only",
        "claim_limit": "Threshold is not tuned on test or OOD evaluation samples.",
    }


def evaluate_ood(
    known_test_scores: Sequence[float],
    ood_test_scores: Sequence[float],
    *,
    threshold: float,
) -> dict:
    """Evaluate a frozen validation threshold on held-out known/OOD samples."""
    known = _finite_scores(known_test_scores, "known test scores")
    unknown = _finite_scores(ood_test_scores, "OOD test scores")
    if not math.isfinite(float(threshold)):
        raise ValueError("threshold must be finite")
    false_positives = sum(score > threshold for score in known)
    true_positives = sum(score > threshold for score in unknown)
    false_negatives = len(unknown) - true_positives
    return {
        "schema_version": "wameed.ood-evaluation.v1",
        "threshold": float(threshold),
        "known_test_samples": len(known),
        "ood_test_samples": len(unknown),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "true_negatives": len(known) - false_positives,
        "ood_recall": true_positives / len(unknown),
        "known_false_positive_rate": false_positives / len(known),
        "ood_miss_rate": false_negatives / len(unknown),
        "threshold_source": "frozen_validation_only",
    }
