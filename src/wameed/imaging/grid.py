"""Stage 2b — Cell grid detection & cell extraction (master §12.3 steps 5–8).

Method (classical, no learned components at Phase 4):
1. Rectified module image -> binary segmentation of bright cell areas.
2. Column/row intensity projections -> periodic valleys = inter-cell gaps.
3. Valley positions -> grid lines -> rows x cols estimate.
4. Cell extraction with mapping back to ORIGINAL image coordinates via the
   stored inverse homography (master §12.3 step 7: "crop each cell while
   preserving the mapping").
5. Verification: expected vs found count, MEASURED edge-touching cells, and
   per-cell mean intensity recorded for sanity checks (master §12.3 step 8).

Phase 4.1 (Workstream 4.1/4.2, decision D-017) — acceptance is DECOMPOSED.
Historically ``found`` could become True whenever the expected row/column
counts matched, even when detected cells violated the minimum cell size — a
correct count silently overriding invalid geometry. Acceptance is now five
explicit, machine-readable checks:

1. ``detection``           — valley lines found and grid bounds built.
2. ``count_match``         — expected counts match (True/False/None when no
                              expectation was configured). NEVER overrides
                              geometry validity.
3. ``cell_geometry_valid`` — every cell has positive width/height.
4. ``min_cell_size_valid`` — every cell respects ``min_cell_size_px``.
5. ``accepted``            — detection AND geometry AND size AND count (when
                              expected). ``found`` mirrors ``accepted``.

Failures carry machine-readable ``reason_codes`` (NO_COLUMN_VALLEYS,
NO_ROW_VALLEYS, CELL_BELOW_MIN_SIZE, CELL_GEOMETRY_INVALID, COUNT_MISMATCH)
plus human-readable ``reasons``. The detector reports uncertainty or failure
instead of inventing a valid grid; expected dimensions are fully configurable
(not hardcoded 2x3).

All outputs are honest: when assumptions fail the function reports failure
with reasons instead of returning an unvalidated grid.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .coordinates import CoordinateTransform

REASON_NO_COL_VALLEYS = "NO_COLUMN_VALLEYS"
REASON_NO_ROW_VALLEYS = "NO_ROW_VALLEYS"
REASON_CELL_BELOW_MIN_SIZE = "CELL_BELOW_MIN_SIZE"
REASON_CELL_GEOMETRY_INVALID = "CELL_GEOMETRY_INVALID"
REASON_COUNT_MISMATCH = "COUNT_MISMATCH"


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


def _validate_expectations(expected_rows: int | None,
                           expected_cols: int | None) -> None:
    """Expected grid dimensions are configurable and must be sane when given."""
    for name, value in (("expected_rows", expected_rows), ("expected_cols", expected_cols)):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1
        ):
            raise ValueError(f"{name} must be a positive int when provided, got {value!r}")


def detect_cell_grid(rectified_gray: np.ndarray,
                     expected_rows: int | None = None,
                     expected_cols: int | None = None,
                     min_cell_size_px: int = 40,
                     max_size_cv: float = 0.5) -> dict[str, Any]:
    """Detect the cell grid on a rectified module image with DECOMPOSED acceptance.

    Returns rows/cols counts, grid-line positions (x for columns, y for rows),
    a ``checks`` block (machine-readable), ``reason_codes``, and honest
    ``reasons``. Raises nothing: failures are reported via ``found=False``.
    """
    _validate_expectations(expected_rows, expected_cols)
    if isinstance(min_cell_size_px, bool) or not isinstance(min_cell_size_px, int) \
            or min_cell_size_px < 1:
        raise ValueError("min_cell_size_px must be a positive int")
    if not np.isfinite(max_size_cv) or max_size_cv < 0:
        raise ValueError("max_size_cv must be a finite non-negative number")
    h, w = rectified_gray.shape[:2]
    img = rectified_gray.astype(np.uint8)
    blurred = cv2.GaussianBlur(img, (7, 7), 0)
    _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    col_profile = mask.mean(axis=0) / 255.0   # brightness per column
    row_profile = mask.mean(axis=1) / 255.0

    min_gap = max(6, int(min_cell_size_px) // 4)
    col_lines = _find_valleys(col_profile, min_gap)
    row_lines = _find_valleys(row_profile, min_gap)

    col_bounds = [0] + col_lines + [w]
    row_bounds = [0] + row_lines + [h]

    def _cell_sizes(bounds: list[int]) -> list[int]:
        return [b2 - b1 for b1, b2 in zip(bounds, bounds[1:])]

    col_sizes = _cell_sizes(col_bounds)
    row_sizes = _cell_sizes(row_bounds)
    n_rows, n_cols = len(row_sizes), len(col_sizes)

    # --- decomposed acceptance checks (D-017) --------------------------------
    checks: dict[str, Any] = {}
    reason_codes: list[str] = []
    reasons: list[str] = []

    checks["detection"] = bool(len(col_lines) >= 1 and len(row_lines) >= 1)
    if not any(col_lines):
        reason_codes.append(REASON_NO_COL_VALLEYS)
        reasons.append("no column valleys detected (grid not detectable)")
    if not any(row_lines):
        reason_codes.append(REASON_NO_ROW_VALLEYS)
        reasons.append("no row valleys detected (grid not detectable)")

    # geometry validity: positive sizes, monotonic bounds
    geometry_ok = bool(
        all(s >= 1 for s in col_sizes) and all(s >= 1 for s in row_sizes)
        and all(b2 > b1 for b1, b2 in zip(col_bounds, col_bounds[1:]))
        and all(b2 > b1 for b1, b2 in zip(row_bounds, row_bounds[1:]))
    )
    checks["cell_geometry_valid"] = geometry_ok
    if not geometry_ok:
        reason_codes.append(REASON_CELL_GEOMETRY_INVALID)
        reasons.append("detected cell geometry invalid (zero/negative or non-monotonic bounds)")

    # minimum cell size validity — a correct count NEVER overrides this
    small_cols = [s for s in col_sizes if s < min_cell_size_px]
    small_rows = [s for s in row_sizes if s < min_cell_size_px]
    size_ok = not small_cols and not small_rows
    checks["min_cell_size_valid"] = size_ok
    if small_cols:
        reason_codes.append(REASON_CELL_BELOW_MIN_SIZE)
        reasons.append(
            f"{len(small_cols)} detected columns narrower than min_cell_size_px={min_cell_size_px}")
    if small_rows:
        reason_codes.append(REASON_CELL_BELOW_MIN_SIZE)
        reasons.append(
            f"{len(small_rows)} detected rows narrower than min_cell_size_px={min_cell_size_px}")

    # expected-count match — informative only, never overrides geometry
    count_match: bool | None = None
    if expected_rows is not None or expected_cols is not None:
        rows_match = expected_rows is None or n_rows == expected_rows
        cols_match = expected_cols is None or n_cols == expected_cols
        count_match = bool(rows_match and cols_match)
        if not count_match:
            expected_rows_text = "*" if expected_rows is None else str(expected_rows)
            expected_cols_text = "*" if expected_cols is None else str(expected_cols)
            reason_codes.append(REASON_COUNT_MISMATCH)
            reasons.append(
                f"grid mismatch: found {n_rows}x{n_cols}, expected "
                f"{expected_rows_text}x{expected_cols_text}"
            )
    checks["count_match"] = count_match

    # uniformity (recorded uncertainty signal, not a hard gate by default)
    def _cv(sizes: list[int]) -> float | None:
        if len(sizes) < 2:
            return None
        mean = float(np.mean(sizes))
        return round(float(np.std(sizes)) / mean, 4) if mean > 0 else None

    uniformity = {
        "col_size_cv": _cv(col_sizes),
        "row_size_cv": _cv(row_sizes),
        "max_size_cv_configured": float(max_size_cv),
        "note": "coefficient of variation of detected cell sizes; high values mean "
                "irregular spacing (recorded signal, reported rather than hidden)",
    }

    # measured edge-touching cells from the bounds themselves (replaces the
    # old 2n+2m-4 formula, Workstream 4.2)
    edge_touching = 0
    for r, (y0, y1) in enumerate(zip(row_bounds, row_bounds[1:])):
        for c, (x0, x1) in enumerate(zip(col_bounds, col_bounds[1:])):
            if y0 == 0 or x0 == 0 or y1 == h or x1 == w:
                edge_touching += 1

    # final acceptance
    accepted = bool(
        checks["detection"] and geometry_ok and size_ok and count_match is not False
    )
    checks["expected_counts_provided"] = count_match is not None
    checks["accepted"] = accepted

    return {
        "found": accepted,
        "accepted": accepted,
        "checks": checks,
        "rows": n_rows,
        "cols": n_cols,
        "column_bounds": [int(b) for b in col_bounds],
        "row_bounds": [int(b) for b in row_bounds],
        "col_valley_lines": [int(v) for v in col_lines],
        "row_valley_lines": [int(v) for v in row_lines],
        "col_cell_sizes_px": [int(s) for s in col_sizes],
        "row_cell_sizes_px": [int(s) for s in row_sizes],
        "verification": {
            "expected_rows": expected_rows,
            "expected_cols": expected_cols,
            "found_rows": n_rows,
            "found_cols": n_cols,
            "count_match": count_match,
            "edge_touching_cells": int(edge_touching),
        },
        "uniformity": uniformity,
        "reason_codes": reason_codes,
        "reasons": reasons,
        "mask_brightness_fraction": float(mask.mean() / 255.0),
    }


def extract_cells(rectified_gray: np.ndarray, grid: dict[str, Any],
                  transform: CoordinateTransform | None = None) -> list[dict[str, Any]]:
    """Crop every cell from the rectified image per the detected grid.

    Each record carries ``cell_id`` (r{row}c{col}), bbox in rectified coords,
    mean/std intensity, MEASURED ``edge_touching`` flag (master §12.3 step 8),
    and — Phase 4.1, Workstream 2.3 — traceable original-module coordinates:
    the perspective polygon from :func:`cell_bbox_in_original` when a valid
    transform exists, with an explicit ``coordinate_mapping`` status. A
    perspective polygon is used (never an axis-aligned rectangle) so no
    meaningful geometry is lost; partial (frame-touching) cells are flagged.
    """
    cells: list[dict[str, Any]] = []
    if not grid.get("found"):
        return cells
    row_pairs = list(zip(grid["row_bounds"], grid["row_bounds"][1:]))
    col_pairs = list(zip(grid["column_bounds"], grid["column_bounds"][1:]))
    h_img, w_img = rectified_gray.shape[:2]
    for r, (y0, y1) in enumerate(row_pairs):
        for c, (x0, x1) in enumerate(col_pairs):
            patch = rectified_gray[y0:y1, x0:x1]
            if patch.size == 0:
                continue
            edge = (y0 == 0 or x0 == 0 or y1 == h_img or x1 == w_img)
            record: dict[str, Any] = {
                "cell_id": f"r{r + 1}c{c + 1}",
                "row": r + 1,
                "col": c + 1,
                "bbox_rectified": [int(x0), int(y0), int(x1), int(y1)],
                "width_px": int(x1 - x0),
                "height_px": int(y1 - y0),
                "area_px": int((x1 - x0) * (y1 - y0)),
                "mean_intensity": round(float(patch.mean()), 2),
                "std_intensity": round(float(patch.std()), 2),
                "edge_touching": bool(edge),
                "partial": bool(edge),   # frame-touching cells are partial candidates
            }
            if transform is not None and transform.is_valid:
                record["bbox_original_polygon_xy"] = cell_bbox_in_original(
                    record["bbox_rectified"], transform.H)
                record["coordinate_mapping"] = {
                    "status": "full_chain",
                    "from_frame": "rectified_module",
                    "to_frame": "original_module",
                    "method": "inverse homography via cell_bbox_in_original",
                }
            else:
                record["bbox_original_polygon_xy"] = None
                status = "transform_invalid" if transform is not None else "transform_unavailable"
                record["coordinate_mapping"] = {
                    "status": status,
                    "from_frame": "rectified_module",
                    "to_frame": "original_module",
                    "method": None,
                    "reason": "no valid rectification transform; original coordinates not claimed",
                }
            cells.append(record)
    return cells


def cell_bbox_in_original(bbox_rectified: list[int], homography: Any) -> list[list[float]]:
    """Map a rectified-cell bbox back to ORIGINAL image coordinates (§12.3 step 7).

    Uses the inverse homography recorded during rectification. Returns the 4
    corner points (not an axis-aligned box: perspective corners are honest).
    Used by :func:`extract_cells` in the actual pipeline (Phase 4.1) — this is
    no longer an unused utility.
    """
    x0, y0, x1, y1 = bbox_rectified
    pts = np.array([[[x0, y0]], [[x1, y0]], [[x1, y1]], [[x0, y1]]], dtype=np.float64)
    H_inv = np.linalg.inv(np.asarray(homography, dtype=np.float64))
    mapped = cv2.perspectiveTransform(pts, H_inv).reshape(4, 2)
    return [[round(float(x), 2), round(float(y), 2)] for x, y in mapped]
