"""Phase 4.1 geometry tests (Workstream 2.5/2.6, P41-004/007).

Key distinction under test: the corner-fitting residual (4 correspondences
used to fit a four-point homography) is reported SEPARATELY from INDEPENDENT
validation against ground-truth internal points that never participated in
the fit.
"""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from wameed.imaging.geometry import (
    GeometryError,
    estimate_homography,
    rectify,
    serialize_rectification,
    validate_homography_points,
)
from wameed.imaging.synthetic import apply_perspective, synthetic_module


def _warped_module(strength=0.10, seed=51):
    mod = synthetic_module(rows=2, cols=3, seed=51)
    warped, corners = apply_perspective(mod, strength=strength, seed=seed)
    # rebuild the same GT homography apply_perspective used (4-point fit -> deterministic)
    h, w = mod.shape[:2]
    src = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float64)
    H_gt, _ = cv2.findHomography(src.reshape(-1, 1, 2), corners.reshape(-1, 1, 2), 0)
    return mod, warped, corners, H_gt


def _cell_centers(mod_shape, rows=2, cols=3, margin=30, cell=260, gap=24):
    """Known internal landmarks: cell centers in ORIGINAL module coordinates."""
    centers = []
    for r in range(rows):
        for c in range(cols):
            x0 = margin + c * (cell + gap)
            y0 = margin + r * (cell + gap)
            centers.append([x0 + cell / 2, y0 + cell / 2])
    return np.array(centers, dtype=np.float64)


def test_corner_fit_error_is_labeled_as_fitting_residual():
    src = np.array([[0, 0], [99, 0], [99, 99], [0, 99]], dtype=np.float64)
    dst = src + 5.0
    hom = estimate_homography(src, dst)
    assert "corner_fitting_residual" in hom["error_basis"]
    assert "NOT" in hom["error_basis"]


def test_independent_validation_on_synthetic_ground_truth():
    """Internal landmarks (cell centers) validate the rectification homography
    INDEPENDENTLY of the 4 corners used for fitting."""
    mod, warped, corners, H_gt = _warped_module()
    h, w = mod.shape[:2]
    centers = _cell_centers(mod.shape)
    warped_centers = cv2.perspectiveTransform(centers.reshape(-1, 1, 2), H_gt).reshape(-1, 2)
    # GT rectified positions: the module frame maps to the full output frame
    out_w, out_h = 900, 600
    expected = np.stack([centers[:, 0] * (out_w - 1) / (w - 1),
                         centers[:, 1] * (out_h - 1) / (h - 1)], axis=1)
    res = rectify(warped, corners, (out_w, out_h))
    H_est = res["homography"]["matrix"]
    validation = validate_homography_points(H_est, warped_centers, expected)
    assert validation["independent"] is True
    assert validation["n_control_points"] == 6
    # independent transfer error must be small — measured on points the fit
    # never saw (the corner-fit residual is a different, non-independent number)
    assert validation["max_error_px"] < 5.0, validation
    # the two error notions are separate fields in the rectification record
    assert res["homography"]["max_reprojection_error_px"] is not None
    assert "corner_fitting_residual" in res["homography"]["error_basis"]


def test_independent_validation_detects_wrong_homography():
    """A deliberately perturbed homography must FAIL independent validation —
    proving the validator has real discrimination power."""
    mod, warped, corners, H_gt = _warped_module()
    h, w = mod.shape[:2]
    centers = _cell_centers(mod.shape)
    warped_centers = cv2.perspectiveTransform(centers.reshape(-1, 1, 2), H_gt).reshape(-1, 2)
    expected = np.stack([centers[:, 0] * 899 / (w - 1), centers[:, 1] * 599 / (h - 1)], axis=1)
    # perturb the estimated homography with a 40 px translation: independent
    # validation must notice what corner-fitting never could
    H_perturbed = np.array([[1.0, 0.0, 40.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    res = rectify(warped, corners, (900, 600))
    bad_H = res["homography"]["matrix"] @ H_perturbed
    validation = validate_homography_points(bad_H, warped_centers, expected)
    assert validation["max_error_px"] > 5.0


def test_rectification_record_is_complete_and_serializable():
    mod, warped, corners, _H_gt = _warped_module()
    res = rectify(warped, corners, (900, 600))
    hom = res["homography"]
    for key in ("matrix", "matrix_inverse", "source_corners_xy",
                "destination_corners_xy", "output_size",
                "max_reprojection_error_px", "error_basis",
                "numerical_roundtrip_max_error_px", "valid",
                "reprojection_errors_px", "inliers", "determinant", "condition_number"):
        assert key in hom
    assert np.allclose(hom["matrix"] @ hom["matrix_inverse"], np.eye(3), atol=1e-9)
    assert hom["numerical_roundtrip_max_error_px"] < 1e-6
    assert hom["valid"] is True
    snap = serialize_rectification(res)
    import json
    payload = json.dumps(snap)  # strict-JSON safe with matrices inside
    assert "matrix_inverse" in payload


def test_rectify_rejects_invalid_output_size():
    mod = np.full((200, 200), 128, dtype=np.uint8)
    corners = np.array([[0, 0], [199, 0], [199, 199], [0, 199]], dtype=np.float64)
    with pytest.raises(GeometryError, match="invalid rectification output size"):
        rectify(mod, corners, (4, 4))


def test_degenerate_quads_rejected_typed():
    collinear = np.array([[0, 0], [10, 0], [20, 0], [30, 0]], dtype=np.float64)
    with pytest.raises(GeometryError, match="degenerate"):
        estimate_homography(collinear, collinear + 5)
    nonfinite = np.array([[0, 0], [10, 0], [10, np.nan], [0, 10]])
    with pytest.raises(GeometryError, match="non-finite"):
        estimate_homography(nonfinite, nonfinite + 5)


def test_strong_perspective_still_rectifies():
    mod, warped, corners, H_gt = _warped_module(strength=0.22)
    res = rectify(warped, corners, (900, 600))
    assert res["homography"]["valid"] is True
    h, w = mod.shape[:2]
    centers = _cell_centers(mod.shape)
    warped_centers = cv2.perspectiveTransform(centers.reshape(-1, 1, 2), H_gt).reshape(-1, 2)
    expected = np.stack([centers[:, 0] * 899 / (w - 1), centers[:, 1] * 599 / (h - 1)], axis=1)
    validation = validate_homography_points(res["homography"]["matrix"], warped_centers, expected)
    # strong warp: honest loose tolerance, still measured independently
    assert validation["max_error_px"] < 15.0, validation


def test_rotated_module_rectification_roundtrip():
    mod = synthetic_module(rows=2, cols=3, seed=52)
    h, w = mod.shape[:2]
    # 8-degree in-plane rotation: mild perspective-free case
    M = cv2.getRotationMatrix2D((w / 2, h / 2), 8, 1.0)
    rotated = cv2.warpAffine(mod, M, (w, h))
    corners = (M @ np.stack([np.array([0, 0, 1.0]), [w - 1, 0, 1.0],
                             [w - 1, h - 1, 1.0], [0, h - 1, 1.0]]).T).T
    res = rectify(rotated.astype(np.uint8), corners, (900, 600))
    assert res["homography"]["numerical_roundtrip_max_error_px"] < 1e-6
    assert res["homography"]["max_reprojection_error_px"] < 1.0
