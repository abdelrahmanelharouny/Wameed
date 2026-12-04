"""Quality gate tests (FR-004): metrics, verdicts, threshold sourcing."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.quality import (
    DEFAULT_THRESHOLDS,
    assess_quality,
    compute_quality_metrics,
)


def _flat(value=170, size=200, noise=1.0, seed=0):
    rng = np.random.default_rng(seed)
    return np.clip(rng.normal(value, noise, (size, size)), 0, 255).astype(np.uint8)


def test_healthy_cell_passes():
    img = _flat(170, noise=2.0)
    q = assess_quality(img)
    assert q.status in ("PASS", "WARN")
    assert q.metrics["saturation_ratio"] == 0.0
    assert q.threshold_source.startswith("placeholder")


def test_saturated_image_retake():
    img = _flat(170)
    img[:20, :] = 255  # ~10% saturated > 2% limit
    q = assess_quality(img)
    assert q.status == "RETAKE"
    assert any("saturation" in r for r in q.reasons)


def test_blurry_image_retake():
    # smooth two-value gradient -> very low Laplacian variance
    y, x = np.mgrid[0:200, 0:200]
    img = (170 + 20 * np.sin(x / 40)).astype(np.uint8)
    q = assess_quality(img)
    assert q.status == "RETAKE"
    assert any("blur" in r for r in q.reasons)


def test_bright_border_warns_ambient():
    img = _flat(40)  # dark cell (dark-field EL-like)
    img[:10, :] = 220
    img[-10:, :] = 220
    img[:, :10] = 220
    img[:, -10:] = 220
    q = assess_quality(img)
    assert q.status == "WARN"
    assert any("border" in r for r in q.reasons)


def test_thresholds_configurable_and_recorded():
    img = _flat(170)
    q = assess_quality(img, thresholds={"blur_min_score": 1e9},
                       threshold_source="test_config_v1")
    assert q.threshold_source == "test_config_v1"
    assert q.status == "RETAKE"  # impossible blur threshold


def test_metrics_keys_present():
    m = compute_quality_metrics(_flat(150))
    for key in ("saturation_ratio", "underexposure_ratio", "blur_score_laplacian_var",
                "snr_proxy", "ambient_border_ring_mean", "usable_roi_ratio"):
        assert key in m


def test_snr_proxy_separates_noise_levels():
    from wameed.imaging.synthetic import synthetic_cell

    base = synthetic_cell(300, seed=1).astype(np.float64)
    rng = np.random.default_rng(0)
    clean = np.clip(base, 0, 255).astype(np.uint8)
    noisy = np.clip(base + rng.normal(0, 12, base.shape), 0, 255).astype(np.uint8)
    assert compute_quality_metrics(clean)["snr_proxy"] > compute_quality_metrics(noisy)["snr_proxy"]


def test_defaults_are_documented_placeholders():
    assert "saturation_max_ratio" in DEFAULT_THRESHOLDS
