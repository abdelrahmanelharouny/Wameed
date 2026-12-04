"""Stage 2a — Module boundary detection, homography & perspective rectification
(master §12.3 steps 1–4; SRS FR-006).

Design rules:
- Corner convention everywhere: ``[TL, TR, BR, BL]``.
- If no quadrilateral boundary can be found, the image frame is used AND the
  fallback is recorded honestly in the stage outputs (never silent).
- Homography is estimated with RANSAC and verified by reprojection error;
  it is applied ONLY to full-module images. Pre-corrected cell-level dataset
  images must never be re-rectified (master §12.3 last rule).
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

CornerOrder = ("TL", "TR", "BR", "BL")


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
    """
    src = np.asarray(src_corners, dtype=np.float64).reshape(4, 2)
    dst = np.asarray(dst_corners, dtype=np.float64).reshape(4, 2)
    H, status = cv2.findHomography(src.reshape(-1, 1, 2), dst.reshape(-1, 1, 2), cv2.RANSAC, 5.0)
    if H is None:
        raise ValueError("homography estimation failed (degenerate correspondences?)")
    proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(4, 2)
    errors = np.linalg.norm(proj - dst, axis=1)
    return {
        "matrix": H,
        "reprojection_errors_px": [round(float(e), 4) for e in errors],
        "max_reprojection_error_px": round(float(errors.max()), 4),
        "inliers": int(status.sum()),
    }


def rectify(gray: np.ndarray, corners: np.ndarray, output_size: tuple[int, int]) -> dict[str, Any]:
    """Perspective-correct ``gray`` so ``corners`` map to the full output frame.

    Returns the rectified array plus the homography record (matrix + errors).
    """
    h_out, w_out = int(output_size[1]), int(output_size[0])
    src = np.asarray(corners, dtype=np.float64).reshape(4, 2)
    dst = np.array([[0, 0], [w_out - 1, 0], [w_out - 1, h_out - 1], [0, h_out - 1]], dtype=np.float64)
    hom = estimate_homography(src, dst)
    warped = cv2.warpPerspective(gray.astype(np.uint8), hom["matrix"], (w_out, h_out),
                                 flags=cv2.INTER_LINEAR)
    return {"image": warped, "homography": hom, "output_size": [int(w_out), int(h_out)]}
