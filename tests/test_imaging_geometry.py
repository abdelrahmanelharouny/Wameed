"""Geometry tests: boundary detection, homography, rectification (synthetic ground truth)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.geometry import (
    detect_module_boundary,
    estimate_homography,
    rectify,
)
from wameed.imaging.synthetic import apply_perspective, synthetic_module


@pytest.fixture
def warped_module():
    mod = synthetic_module(rows=2, cols=3, seed=3)
    warped, corners = apply_perspective(mod, strength=0.08, seed=3)
    return warped, corners


def test_boundary_detected_on_module(warped_module):
    warped, _ = warped_module
    res = detect_module_boundary(warped)
    assert res["found"] is True
    assert res["fallback_used"] is False
    corners = np.asarray(res["corners"])
    assert corners.shape == (4, 2)


def test_boundary_corner_order_tl_tr_br_bl(warped_module):
    warped, _ = warped_module
    corners = np.asarray(detect_module_boundary(warped)["corners"])
    # TL has min x+y; BR has max x+y
    assert corners[0].sum() == corners.sum(axis=1).min()
    assert corners[2].sum() == corners.sum(axis=1).max()


def test_plain_cell_falls_back_honestly():
    from wameed.imaging.synthetic import synthetic_cell

    cell = synthetic_cell(300, seed=1)  # full-frame cell: boundary = whole image
    res = detect_module_boundary(cell)
    assert res["found"] is False and res["fallback_used"] is True
    assert "image frame" in res["note"]


def test_homography_roundtrip_error_tiny():
    src = np.array([[0, 0], [99, 0], [99, 99], [0, 99]], dtype=np.float64)
    dst = src + np.array([[3.0, -2.0], [4.0, 1.0], [2.5, 3.5], [1.0, 2.0]])
    hom = estimate_homography(src, dst)
    assert hom["max_reprojection_error_px"] < 1e-3
    assert hom["inliers"] == 4


def test_homography_degenerate_raises():
    src = np.zeros((4, 2), dtype=np.float64)
    with pytest.raises(ValueError, match="homography estimation failed"):
        estimate_homography(src, src)


def test_rectify_maps_corners_to_frame(warped_module):
    warped, corners = warped_module
    res = rectify(warped, corners, (400, 300))
    out = res["image"]
    assert out.shape == (300, 400)
    assert res["homography"]["max_reprojection_error_px"] < 1.0
    # rectified content should be bright where cells fill the frame
    center = out[100:200, 150:250]
    assert center.mean() > 100


def test_rectify_inverse_maps_back(warped_module):
    warped, corners = warped_module
    res = rectify(warped, corners, (400, 300))
    H = res["homography"]["matrix"]
    from wameed.imaging.grid import cell_bbox_in_original

    pts = cell_bbox_in_original([200, 150, 300, 250], H)
    for px, py in pts:
        assert 0 <= px <= warped.shape[1] + 1
        assert 0 <= py <= warped.shape[0] + 1
