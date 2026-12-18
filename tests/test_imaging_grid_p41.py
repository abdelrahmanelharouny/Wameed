"""Phase 4.1 grid acceptance decomposition tests (Workstream 4.1/4.2, P41-011).

Core regression: a matching row/column count must NEVER override invalid cell
geometry. Constructs a rectified module containing a sliver column and proves
the detector refuses acceptance even when the expected counts match.
"""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.geometry import rectify
from wameed.imaging.grid import detect_cell_grid, extract_cells
from wameed.imaging.synthetic import apply_perspective, synthetic_module


@pytest.fixture
def rectified_module():
    mod = synthetic_module(rows=2, cols=3, seed=41)
    warped, corners = apply_perspective(mod, strength=0.08, seed=41)
    res = rectify(warped, corners, (900, 600))
    return res["image"]


def _with_sliver_band(rectified: np.ndarray) -> np.ndarray:
    """Paint a dark vertical band inside the first cell near its right edge,
    leaving a narrow bright sliver between the band and the inter-cell gap."""
    img = rectified.copy()
    img[20:580, 270:276] = 25  # full-height band, 6 px wide
    return img


def test_matching_count_never_overrides_min_cell_size(rectified_module):
    img = _with_sliver_band(rectified_module)
    grid1 = detect_cell_grid(img, min_cell_size_px=60)
    assert grid1["checks"]["min_cell_size_valid"] is False
    assert grid1["found"] is False

    # NOW set expectations to whatever was found: counts DO match by
    # construction, but acceptance must STILL be refused (the Phase 4 bug
    # accepted exactly this configuration).
    grid2 = detect_cell_grid(img, expected_rows=grid1["rows"],
                             expected_cols=grid1["cols"], min_cell_size_px=60)
    assert grid2["verification"]["count_match"] is True
    assert grid2["found"] is False
    assert grid2["checks"]["accepted"] is False
    assert "CELL_BELOW_MIN_SIZE" in grid2["reason_codes"]
    assert any("narrower than min_cell_size_px" in r for r in grid2["reasons"])


def test_acceptance_decomposition_keys_present(rectified_module):
    grid = detect_cell_grid(rectified_module, expected_rows=2, expected_cols=3,
                            min_cell_size_px=60)
    checks = grid["checks"]
    for key in ("detection", "count_match", "cell_geometry_valid",
                "min_cell_size_valid", "accepted", "expected_counts_provided"):
        assert key in checks
    assert checks["detection"] and checks["cell_geometry_valid"]
    assert checks["min_cell_size_valid"] and checks["accepted"]
    assert grid["accepted"] is True and grid["found"] is True
    assert grid["reason_codes"] == []


def test_edge_touching_cells_measured_not_formulated(rectified_module):
    """The old formula (2n+2m-4 = 8 for 2x3) over-counted; every frame-touching
    cell must be measured from the bounds. A 2x3 grid has 6 frame-touching cells."""
    grid = detect_cell_grid(rectified_module, expected_rows=2, expected_cols=3,
                            min_cell_size_px=60)
    assert grid["verification"]["edge_touching_cells"] == 6


def test_uniformity_signals_irregular_layout(rectified_module):
    clean = detect_cell_grid(rectified_module, min_cell_size_px=60)
    sliver = detect_cell_grid(_with_sliver_band(rectified_module), min_cell_size_px=60)
    assert clean["uniformity"]["col_size_cv"] is not None
    assert sliver["uniformity"]["col_size_cv"] > clean["uniformity"]["col_size_cv"]


def test_non_standard_layout_configurable():
    """Expected dims are fully configurable — a 2x4 layout is not hardcoded to 2x3.
    (A single-row 1xN layout has no interior row separators by construction and
    is honestly reported undetectable — the documented segmentation limitation.)"""
    mod = synthetic_module(rows=2, cols=4, seed=42)
    warped, corners = apply_perspective(mod, strength=0.06, seed=42)
    img = rectify(warped, corners, (1200, 620))["image"]
    grid = detect_cell_grid(img, expected_rows=2, expected_cols=4, min_cell_size_px=60)
    assert grid["found"] is True
    assert grid["rows"] == 2 and grid["cols"] == 4


def test_invalid_expectations_rejected():
    img = np.full((400, 400), 170, dtype=np.uint8)
    with pytest.raises(ValueError, match="expected_rows"):
        detect_cell_grid(img, expected_rows=0)
    with pytest.raises(ValueError, match="expected_cols"):
        detect_cell_grid(img, expected_cols=-2)


def test_count_mismatch_recorded_as_machine_code(rectified_module):
    grid = detect_cell_grid(rectified_module, expected_rows=3, expected_cols=3,
                            min_cell_size_px=60)
    assert grid["found"] is False
    assert "COUNT_MISMATCH" in grid["reason_codes"]
    assert grid["checks"]["count_match"] is False


def test_extract_cells_marks_partial_cells(rectified_module):
    grid = detect_cell_grid(rectified_module, expected_rows=2, expected_cols=3,
                            min_cell_size_px=60)
    cells = extract_cells(rectified_module, grid)
    assert all(c["edge_touching"] == c["partial"] for c in cells)
    assert all("coordinate_mapping" in c for c in cells)
    assert all(c["coordinate_mapping"]["status"] ==
               ("transform_unavailable" if c["bbox_original_polygon_xy"] is None else "full_chain")
               for c in cells)



def test_single_expected_axis_is_enforced(rectified_module):
    grid = detect_cell_grid(
        rectified_module, expected_rows=99, expected_cols=None, min_cell_size_px=60
    )
    assert grid["verification"]["count_match"] is False
    assert grid["found"] is False
    assert "COUNT_MISMATCH" in grid["reason_codes"]



def test_invalid_minimum_cell_size_and_boolean_dimensions_are_rejected(rectified_module):
    with pytest.raises(ValueError, match="min_cell_size_px"):
        detect_cell_grid(rectified_module, min_cell_size_px=0)
    with pytest.raises(ValueError, match="expected_rows"):
        detect_cell_grid(rectified_module, expected_rows=True)
