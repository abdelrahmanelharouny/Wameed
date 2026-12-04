"""Enhancement ops + crack preservation tests (master §12.2 + Phase 4 gate)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.enhance import OPS, apply_op, crack_preservation
from wameed.imaging.synthetic import synthetic_cell, synthetic_crack_mask


@pytest.fixture
def cracked_cell():
    crack = (50.0, 40.0, 240.0, 250.0)
    img = synthetic_cell(300, crack=crack, seed=5)
    return img, synthetic_crack_mask((300, 300), crack)


def test_registry_has_expected_ops():
    for name in ("clahe", "gaussian_blur", "median_blur", "bilateral",
                 "fast_nlm", "unsharp_mask", "clip_percentiles", "normalize_minmax"):
        assert name in OPS


def test_unknown_op_raises():
    with pytest.raises(KeyError, match="unknown enhancement op"):
        apply_op("magic_filter", np.zeros((16, 16), dtype=np.uint8))


def test_source_not_mutated(cracked_cell):
    img, _ = cracked_cell
    snapshot = img.copy()
    apply_op("clahe", img)
    assert (img == snapshot).all()


def test_gaussian_blur_erases_thin_crack(cracked_cell):
    """Master gate evidence: smoothing must visibly damage 1-px cracks."""
    img, mask = cracked_cell
    out, _ = apply_op("gaussian_blur", img, ksize=5)
    m = crack_preservation(img, out, mask)
    assert m["contrast_ratio"] < 0.6


def test_clahe_preserves_crack(cracked_cell):
    img, mask = cracked_cell
    out, _ = apply_op("clahe", img)
    m = crack_preservation(img, out, mask)
    assert m["contrast_ratio"] >= 0.8


def test_median_blur_removes_1px_line(cracked_cell):
    img, mask = cracked_cell
    out, _ = apply_op("median_blur", img, ksize=3)
    m = crack_preservation(img, out, mask)
    assert m["contrast_ratio"] < 0.2


def test_empty_mask_raises():
    img = synthetic_cell(64, seed=1)
    with pytest.raises(ValueError, match="empty crack mask"):
        crack_preservation(img, img, np.zeros((64, 64), dtype=bool))


def test_op_records_duration_and_change_ratio(cracked_cell):
    img, _ = cracked_cell
    out, rec = apply_op("clahe", img)
    assert rec["op"] == "clahe" and rec["duration_ms"] >= 0
    assert 0 <= rec["changed_pixels_ratio"] <= 1
