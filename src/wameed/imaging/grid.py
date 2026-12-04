"""Stage 2b — Cell grid detection & cell extraction (master §12.3 steps 5–8).

Method (classical, no learned components at Phase 4):
1. Rectified module image -> binary segmentation of bright cell areas.
2. Column/row intensity projections -> periodic valleys = inter-cell gaps.
3. Valley positions -> grid lines -> rows x cols estimate.
4. Cell extraction with mapping back to ORIGINAL image coordinates via the
   stored homography (master §12.3 step 7: "crop each cell while preserving the mapping").
5. Verification: expected vs found count, edge-touching cells flagged, and
   per-cell mean intensity recorded for sanity checks (master §12.3 step 8).

All outputs are honest: when assumptions fail (no valleys, degenerate sizes)
the function reports failure instead of inventing a grid.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _find_runs(profile: np.ndarray, threshold_frac: float) -> tuple[list[tuple[int, int]], int]:
    """Contiguous below-threshold runs as (start, end_exclusive) pairs."""
    thr = float(profile.max()) * threshold_frac
    below = profile < thr
    runs: list[tuple[int, int]] = []
    run_start = None
    for i, flag in enumerate(below):
        if flag and run_start is None:
            run_start = i
        elif not flag and run_start is not None:
            runs.append((run_start, i))
            run_start = None
    if run_start is not None:
        runs.append((run_start, len(below)))
    return runs, int(thr)


def _find_valleys(profile: np.ndarray, min_gap_px: int, threshold_frac: float = 0.55) -> list[int]:
    """Interior gap-line positions from below-threshold runs.

    Runs that TOUCH the profile edges are the dark module frame, not cell
    separators — they are excluded from grid lines (grid bounds still use the
    frame edges implicitly via 0 and len(profile)).
    """
    runs, _ = _find_runs(profile, threshold_frac)
    n = len(profile)
    valleys: list[int] = []
    for start, end in runs:
        touches_edge = (start == 0) or (end == n)
        width = end - start
        if touches_edge or width < 2:
            continue  # frame or noise run
        valleys.append((start + end - 1) // 2)
    merged: list[int] = []
    for v in valleys:
        if not merged or v - merged[-1] >= min_gap_px:
            merged.append(v)
    return merged


def detect_cell_grid(rectified_gray: np.ndarray,
                     expected_rows: int | None = None,
                     expected_cols: int | None = None,
                     min_cell_size_px: int = 40) -> dict[str, Any]:
    """Detect the cell grid on a rectified module image.

    Returns rows/cols counts, grid-line positions (x for columns, y for rows)
    and a verification block. Raises nothing: failures are reported via
    ``found=False`` with reasons (honest behavior).
    """
    h, w = rectified_gray.shape[:2]
    img = rectified_gray.astype(np.uint8)
    blurred = cv2.GaussianBlur(img, (7, 7), 0)
    _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    col_profile = mask.mean(axis=0) / 255.0   # brightness per column
    row_profile = mask.mean(axis=1) / 255.0

    min_gap = max(6, min_cell_size_px // 4)
    col_lines = _find_valleys(col_profile, min_gap)
    row_lines = _find_valleys(row_profile, min_gap)

    reasons: list[str] = []
    if len(col_lines) < 1:
        reasons.append("no column valleys detected (grid not detectable)")
    if len(row_lines) < 1:
        reasons.append("no row valleys detected (grid not detectable)")

    col_bounds = [0] + col_lines + [w]
    row_bounds = [0] + row_lines + [h]

    def _cell_sizes(bounds: list[int]) -> list[int]:
        return [b2 - b1 for b1, b2 in zip(bounds, bounds[1:])]

    col_sizes = _cell_sizes(col_bounds)
    row_sizes = _cell_sizes(row_bounds)
    small_cols = [s for s in col_sizes if s < min_cell_size_px]
    small_rows = [s for s in row_sizes if s < min_cell_size_px]
    if small_cols:
        reasons.append(f"{len(small_cols)} detected columns narrower than min_cell_size_px={min_cell_size_px}")
    if small_rows:
        reasons.append(f"{len(small_rows)} detected rows narrower than min_cell_size_px={min_cell_size_px}")

    n_rows, n_cols = len(row_sizes), len(col_sizes)
    verification: dict[str, Any] = {
        "expected_rows": expected_rows,
        "expected_cols": expected_cols,
        "found_rows": n_rows,
        "found_cols": n_cols,
        "count_match": None,
        "edge_touching_cells": 2 * n_rows + 2 * n_cols - 4,
    }
    if expected_rows is not None and expected_cols is not None:
        verification["count_match"] = bool(n_rows == expected_rows and n_cols == expected_cols)
        if not verification["count_match"]:
            reasons.append(
                f"grid mismatch: found {n_rows}x{n_cols}, expected {expected_rows}x{expected_cols}"
            )

    found = not reasons or verification["count_match"] is True
    return {
        "found": bool(found and n_rows > 0 and n_cols > 0),
        "rows": n_rows,
        "cols": n_cols,
        "column_bounds": [int(b) for b in col_bounds],
        "row_bounds": [int(b) for b in row_bounds],
        "col_valley_lines": [int(v) for v in col_lines],
        "row_valley_lines": [int(v) for v in row_lines],
        "verification": verification,
        "reasons": reasons,
        "mask_brightness_fraction": float(mask.mean() / 255.0),
    }


def extract_cells(rectified_gray: np.ndarray, grid: dict[str, Any]) -> list[dict[str, Any]]:
    """Crop every cell from the rectified image per the detected grid.

    Each record carries ``cell_id`` (r{row}c{col}), bbox in rectified coords,
    mean/std intensity, and an ``edge_touching`` flag (master §12.3 step 8).
    """
    cells: list[dict[str, Any]] = []
    if not grid.get("found"):
        return cells
    row_pairs = list(zip(grid["row_bounds"], grid["row_bounds"][1:]))
    col_pairs = list(zip(grid["column_bounds"], grid["column_bounds"][1:]))
    for r, (y0, y1) in enumerate(row_pairs):
        for c, (x0, x1) in enumerate(col_pairs):
            patch = rectified_gray[y0:y1, x0:x1]
            if patch.size == 0:
                continue
            edge = (y0 == 0 or x0 == 0 or y1 == rectified_gray.shape[0] or x1 == rectified_gray.shape[1])
            cells.append({
                "cell_id": f"r{r + 1}c{c + 1}",
                "row": r + 1,
                "col": c + 1,
                "bbox_rectified": [int(x0), int(y0), int(x1), int(y1)],
                "width_px": int(x1 - x0),
                "height_px": int(y1 - y0),
                "mean_intensity": round(float(patch.mean()), 2),
                "std_intensity": round(float(patch.std()), 2),
                "edge_touching": bool(edge),
            })
    return cells


def cell_bbox_in_original(bbox_rectified: list[int], homography: Any) -> list[list[float]]:
    """Map a rectified-cell bbox back to ORIGINAL image coordinates (§12.3 step 7).

    Uses the inverse homography recorded during rectification. Returns the 4
    corner points (not an axis-aligned box: perspective corners are honest).
    """
    x0, y0, x1, y1 = bbox_rectified
    pts = np.array([[[x0, y0]], [[x1, y0]], [[x1, y1]], [[x0, y1]]], dtype=np.float64)
    H_inv = np.linalg.inv(np.asarray(homography, dtype=np.float64))
    mapped = cv2.perspectiveTransform(pts, H_inv).reshape(4, 2)
    return [[round(float(x), 2), round(float(y), 2)] for x, y in mapped]
