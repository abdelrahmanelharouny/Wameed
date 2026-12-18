"""Calibration, ordinal, and reject-option metric tests."""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("sklearn")

from wameed.classification.metrics import (
    calibrate_probabilities, evaluate_probabilities, expected_calibration_error,
    fit_temperature, multiclass_brier_score, select_uncertainty_threshold,
)


def test_temperature_is_fit_and_applied_as_valid_probability_distribution():
    logits = np.array([[5.0, 0.1, 0.0, -1.0], [0.0, 0.2, 3.0, 0.1], [0.0, 0.0, 0.1, 4.0], [2.0, 1.0, 0.0, -1.0]])
    targets = np.array([0, 2, 3, 0])
    temperature = fit_temperature(logits, targets)
    probs = calibrate_probabilities(logits, temperature)
    assert 0.05 <= temperature <= 20.0
    assert probs.shape == (4, 4)
    assert np.allclose(probs.sum(axis=1), 1.0)


def test_calibration_metrics_are_finite_and_bounded():
    probabilities = np.array([
        [0.8, 0.1, 0.05, 0.05], [0.1, 0.7, 0.1, 0.1],
        [0.05, 0.1, 0.75, 0.1], [0.05, 0.05, 0.1, 0.8],
    ])
    targets = np.array([0, 1, 2, 3])
    assert 0 <= expected_calibration_error(probabilities, targets) <= 1
    assert 0 <= multiclass_brier_score(probabilities, targets) <= 2


def test_uncertainty_cutoff_is_selected_from_validation_confidence():
    confidence = np.array([0.91, 0.80, 0.75, 0.60, 0.50])
    threshold = select_uncertainty_threshold(confidence, min_coverage=0.8)
    assert threshold == 0.60
    assert int((confidence >= threshold).sum()) >= 4


def test_evaluation_reports_ordinal_and_selective_metrics():
    probabilities = np.eye(4, dtype=float) * 0.997 + (np.ones((4, 4)) - np.eye(4)) * (0.003 / 3)
    metrics = evaluate_probabilities(probabilities, np.arange(4), 0.5, 1.2)
    assert metrics["macro_f1"] == pytest.approx(1.0)
    assert metrics["ordinal_severity_mae"] < 0.01
    assert metrics["selective"]["coverage"] == 1.0
    assert metrics["calibration"]["method"].startswith("scalar temperature")
