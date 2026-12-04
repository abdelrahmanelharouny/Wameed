"""Classical feature extraction tests (HOG/LBP, Phase 5 prep)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.features import extract_features
from wameed.imaging.synthetic import synthetic_cell


def test_feature_vector_fixed_length_and_recorded():
    cell = synthetic_cell(300, seed=1)
    out = extract_features(cell)
    assert out["record"]["total_length"] == out["vector"].size
    assert out["record"]["hog"]["length"] > 0
    assert out["record"]["lbp"]["hist_length"] == 10  # P=8 uniform -> P+2 patterns
    assert out["vector"].dtype == np.float32


def test_feature_length_matches_params():
    cell = synthetic_cell(128, seed=2)
    out = extract_features(cell, hog_orientations=6, hog_pixels_per_cell=(16, 16),
                           lbp_p=8, hist_bins=8)
    rec = out["record"]
    expected = rec["hog"]["length"] + rec["lbp"]["hist_length"] + 8 + 4
    assert out["vector"].size == expected


def test_features_deterministic():
    cell = synthetic_cell(200, seed=3)
    a = extract_features(cell)["vector"]
    b = extract_features(cell)["vector"]
    assert np.array_equal(a, b)


def test_different_cells_differ():
    a = extract_features(synthetic_cell(300, n_busbars=2, seed=4))["vector"]
    b = extract_features(synthetic_cell(300, n_busbars=4, seed=5))["vector"]
    assert float(np.linalg.norm(a - b)) > 0.0


def test_gradient_stats_present():
    out = extract_features(synthetic_cell(160, seed=6))
    assert "gradient_stats" in out["record"]
    assert out["record"]["gradient_stats"]["mean"] >= 0
