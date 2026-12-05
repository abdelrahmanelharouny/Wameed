"""Stage 2a — Module boundary detection, homography & perspective rectification
(master §12.3 steps 1–4; SRS FR-006).

Design rules:
- Corner convention everywhere: ``[TL, TR, BR, BL]``.
- If no quadrilateral boundary can be found, the image frame is used AND the
  fallback is recorded honestly in the stage outputs (never silent).
- Homography is estimated with RANSAC; degenerate inputs raise a typed
  :class:`GeometryError` BEFORE cv2 produces a cryptic failure.
- It is applied ONLY to full-module images. Pre-corrected cell-level dataset
  images must never be re-rectified (master §12.3 last rule).

Phase 4.1 (Workstream 2.5, decision D-016) — honest error semantics:
- ``max_reprojection_error_px`` is measured on the SAME four corner
  correspondences used to fit the four-point homography. That is a CORNER
  FITTING RESIDUAL — it is not an independent validation of the
  transformation and must never be reported as "subpixel accuracy across the
  module". The record now carries ``error_basis`` stating this explicitly.
- :func:`validate_homography_points` performs INDEPENDENT validation against
  known ground-truth control points that did NOT participate in the fit
  (synthetic internal landmarks in tests; real control points when available).
- :func:`rectify` additionally records a numerical round-trip consistency
  check (H/H_inv applied to an interior point grid) — again a numerical
  consistency statement, honestly labeled, not an accuracy claim.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .coordinates import CoordinateTransform, matrix_to_lists

CornerOrder = ("TL", "TR", "BR", "BL")


class GeometryError(ValueError):
    """Typed geometry failure (subclassed from ValueError for compatibility)."""


def _order_quad(points: np.ndarray) -> np.ndarray:
    """Order 4 (x, y) points into [TL, TR, BR, BL]."""
    pts = points.reshape(4, 2).astype(np.float64)
    s = pts.sum(axis=1)
    d = pts[:, 0] - pts[:, 1]
    tl = pts[np.argmin(s)]
    br = pts[np.argmax(s)]
    tr = pts[np.argmax(d)]
    bl = pts[np.argmin(d)]
    return np.array([tl, tr, br, bl], dtype=np.float64)


def _check_quad_finite_and_convex(corners: np.ndarray, name: str) -> None:
    """Reject degenerate quads BEFORE homography estimation (Workstream 2.6)."""
    pts = np.asarray(corners, dtype=np.float64).reshape(4, 2)
    if not np.all(np.isfinite(pts)):
        raise GeometryError(f"homography estimation failed: {name} contains non-finite coordinates")
    if len({(p[0], p[1]) for p in pts}) < 4:
        raise GeometryError(
            f"homography estimation failed: {name} has duplicate corners (degenerate quad)")
    x, y = pts[:, 0], pts[:, 1]
    area = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))  # shoelace
    if area < 1e-6:
        raise GeometryError(
            f"homography estimation failed: {name} is degenerate (collinear/near-zero "
            f"area {area:.3g}) — the homography would be singular")


def detect_module_boundary(gray: np.ndarray,
                           min_area_fraction: float = 0.25,
                           close_kernel_px: int = 31) -> dict[str, Any]:
    """Detect the module/cell outline as a quadrilateral.

    Inter-cell gaps are bridged with a morphological closing (``close_kernel_px``)
    so the cell grid reads as one bright region whose outline is the module.
    Returns dict with ``found`` (bool), ``corners`` (4x2 [TL,TR,BR,BL]),
    ``area_fraction`` and ``fallback_used``. When ``found`` is False, callers
    should fall back to the image frame and record it (honest behavior).
    """
    h, w = gray.shape[:2]
    img = gray.astype(np.uint8)
    blurred = cv2.GaussianBlur(img, (5, 5), 0)
    _, otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = max(3, int(close_kernel_px) | 1)
    closed = cv2.morphologyEx(otsu, cv2.MORPH_CLOSE,
                              cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_quad = None
    best_area = 0.0
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area_fraction * w * h:
            continue
        hull = cv2.convexHull(cnt)
        approx = cv2.approxPolyDP(hull, 0.02 * cv2.arcLength(hull, True), True)
        if len(approx) != 4:
            continue
        if area > best_area:
            best_area = area
            best_quad = approx.reshape(4, 2)
    if best_quad is None:
        return {
            "found": False,
            "fallback_used": True,
            "corners": _order_quad(np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])),
            "area_fraction": 1.0,
            "note": "no quadrilateral boundary detected; image frame used as rectification target",
        }
    corners = _order_quad(best_quad)
    quad_area = cv2.contourArea(corners.astype(np.float32))
    return {
        "found": True,
        "fallback_used": False,
        "corners": corners,
        "area_fraction": float(quad_area / (w * h)),
        "note": "boundary detected via Otsu threshold + morphological closing + largest convex quad",
    }


def estimate_homography(src_corners: np.ndarray, dst_corners: np.ndarray) -> dict[str, Any]:
    """Estimate homography (planar-surface assumption, master §12.3 step 3).

    ``src_corners``/``dst_corners``: 4x2 arrays in [TL, TR, BR, BL] order.
    Returns matrix (3x3) + reprojection error in px (max over corners).

    HONEST SEMANTICS (Phase 4.1): the reported error is measured on the same
    four correspondences used for fitting — a corner fitting residual. The
    record carries ``error_basis`` making this explicit; independent
    validation against unused control points is :func:`validate_homography_points`.
    """
    src = np.asarray(src_corners, dtype=np.float64).reshape(4, 2)
    dst = np.asarray(dst_corners, dtype=np.float64).reshape(4, 2)
    _check_quad_finite_and_convex(src, "src_corners")
    _check_quad_finite_and_convex(dst, "dst_corners")
    H, status = cv2.findHomography(src.reshape(-1, 1, 2), dst.reshape(-1, 1, 2), cv2.RANSAC, 5.0)
    if H is None:
        raise GeometryError("homography estimation failed (degenerate correspondences?)")
    det = float(np.linalg.det(H))
    if abs(det) < 1e-12 or not np.all(np.isfinite(H)):
        raise GeometryError(
            f"estimated homography is singular/unstable (det={det:.3g}) — refusing to use it")
    proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(4, 2)
    errors = np.linalg.norm(proj - dst, axis=1)
    cond = float(np.linalg.cond(H))
    return {
        "matrix": H,
        "reprojection_errors_px": [round(float(e), 4) for e in errors],
        "max_reprojection_error_px": round(float(errors.max()), 4),
        "error_basis": "corner_fitting_residual (4 correspondences used for fitting; "
                       "NOT an independent accuracy validation)",
        "inliers": int(status.sum()),
        "determinant": round(det, 10),
        "condition_number": round(cond, 3),
    }


def validate_homography_points(H: np.ndarray, src_points: np.ndarray,
                               dst_points: np.ndarray) -> dict[str, Any]:
    """INDEPENDENT homography validation against known control points.

    ``src_points``/``dst_points``: (N,2) arrays of corresponding points that
    did NOT participate in the homography fit (e.g., synthetic internal
    landmarks with known ground truth). Reports per-point and max transfer
    error — the numbers that may legitimately be called validation error.
    """
    src = np.asarray(src_points, dtype=np.float64).reshape(-1, 2)
    dst = np.asarray(dst_points, dtype=np.float64).reshape(-1, 2)
    if len(src) < 1 or len(src) != len(dst):
        raise GeometryError("control-point sets must be equal, non-empty (N,2) arrays")
    mapped = cv2.perspectiveTransform(src.reshape(-1, 1, 2),
                                      np.asarray(H, dtype=np.float64)).reshape(-1, 2)
    errors = np.linalg.norm(mapped - dst, axis=1)
    return {
        "n_control_points": int(len(src)),
        "independent": True,
        "per_point_errors_px": [round(float(e), 4) for e in errors],
        "max_error_px": round(float(errors.max()), 4),
        "mean_error_px": round(float(errors.mean()), 4),
        "note": "control points did not participate in the fit — independent validation",
    }


def _interior_grid(w: int, h: int, step: int) -> np.ndarray:
    """Deterministic interior point grid for numerical round-trip checks."""
    xs = np.arange(step, w, step, dtype=np.float64)
    ys = np.arange(step, h, step, dtype=np.float64)
    if len(xs) == 0:
        xs = np.array([w / 2.0])
    if len(ys) == 0:
        ys = np.array([h / 2.0])
    xx, yy = np.meshgrid(xs, ys)
    return np.stack([xx.ravel(), yy.ravel()], axis=1)


def rectify(gray: np.ndarray, corners: np.ndarray, output_size: tuple[int, int]) -> dict[str, Any]:
    """Perspective-correct ``gray`` so ``corners`` map to the full output frame.

    Returns the rectified array plus a COMPLETE homography record (Phase 4.1,
    Workstream 2.2): forward + inverse matrices, source/destination corners,
    output dimensions, corner-fitting error, numerical round-trip check,
    determinant/conditioning and a validity flag. Everything serializes to
    JSON via ``matrix_to_lists``.
    """
    h_out, w_out = int(output_size[1]), int(output_size[0])
    if w_out < 8 or h_out < 8:
        raise GeometryError(
            f"invalid rectification output size ({w_out}x{h_out}); minimum 8x8")
    src = np.asarray(corners, dtype=np.float64).reshape(4, 2)
    dst = np.array([[0, 0], [w_out - 1, 0], [w_out - 1, h_out - 1], [0, h_out - 1]], dtype=np.float64)
    hom = estimate_homography(src, dst)
    H = hom["matrix"]
    warped = cv2.warpPerspective(gray.astype(np.uint8), H, (w_out, h_out),
                                 flags=cv2.INTER_LINEAR)

    transform = CoordinateTransform(H, status="valid",
                                    from_frame="original_module", to_frame="rectified_module")
    probe = _interior_grid(w_out, h_out, max(8, min(w_out, h_out) // 8))
    roundtrip_px = transform.roundtrip_error_px(probe)
    H_inv = np.linalg.inv(H)

    record: dict[str, Any] = {
        **hom,
        "matrix_inverse": H_inv,
        "source_corners_xy": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in src],
        "destination_corners_xy": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in dst],
        "output_size": [int(w_out), int(h_out)],
        "numerical_roundtrip_max_error_px": roundtrip_px,
        "numerical_roundtrip_points": int(len(probe)),
        "valid": True,
        "coordinate_frames": {
            "from": "original_module",
            "to": "rectified_module",
            "inverse_direction": "rectified_module -> original_module (matrix_inverse)",
        },
    }
    return {"image": warped, "homography": record, "output_size": [int(w_out), int(h_out)]}


def serialize_rectification(rect_result: dict[str, Any]) -> dict[str, Any]:
    """JSON-safe view of a :func:`rectify` result for processing reports.

    Arrays become nested lists; the CoordinateTransform status and diagnostics
    are included so the report shows whether the ORIGINAL mapping chain is
    usable (Workstream 2.2).
    """
    hom = rect_result["homography"]
    transform = CoordinateTransform(hom["matrix"], status="valid",
                                    from_frame="original_module", to_frame="rectified_module")
    return {
        "output_size": list(rect_result["output_size"]),
        "homography": {
            "matrix": matrix_to_lists(hom["matrix"]),
            "matrix_inverse": matrix_to_lists(hom["matrix_inverse"]),
            "source_corners_xy": hom["source_corners_xy"],
            "destination_corners_xy": hom["destination_corners_xy"],
            "max_reprojection_error_px": hom["max_reprojection_error_px"],
            "error_basis": hom["error_basis"],
            "reprojection_errors_px": hom["reprojection_errors_px"],
            "inliers": hom["inliers"],
            "determinant": hom["determinant"],
            "condition_number": hom["condition_number"],
            "numerical_roundtrip_max_error_px": hom["numerical_roundtrip_max_error_px"],
            "numerical_roundtrip_points": hom["numerical_roundtrip_points"],
            "valid": hom["valid"],
            "coordinate_frames": hom["coordinate_frames"],
        },
        "transform_status": transform.to_dict()["status"],
    }
