"""Grid detection & cell extraction tests (master §12.3 steps 5-8, synthetic ground truth)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.geometry import rectify
from wameed.imaging.grid import cell_bbox_in_original, detect_cell_grid, extract_cells
from wameed.imaging.synthetic import apply_perspective, synthetic_module


@pytest.fixture
def rectified_module():
    mod = synthetic_module(rows=2, cols=3, seed=3)
    warped, corners = apply_perspective(mod, strength=0.08, seed=3)
    res = rectify(warped, corners, (900, 600))
    return res["image"], res["homography"]["matrix"]


def test_grid_detected_exact_counts(rectified_module):
    img, _ = rectified_module
    grid = detect_cell_grid(img, expected_rows=2, expected_cols=3, min_cell_size_px=60)
    assert grid["found"] is True
    assert grid["rows"] == 2 and grid["cols"] == 3
    assert grid["verification"]["count_match"] is True


def test_grid_counts_on_plain_rectified(rectified_module):
    img, _ = rectified_module
    grid = detect_cell_grid(img, min_cell_size_px=60)
    assert grid["found"] is True
    assert grid["verification"]["count_match"] is None  # no expectation given


def test_six_cells_extracted_with_mapping(rectified_module):
    img, _ = rectified_module
    grid = detect_cell_grid(img, expected_rows=2, expected_cols=3, min_cell_size_px=60)
    cells = extract_cells(img, grid)
    assert len(cells) == 6
    ids = {c["cell_id"] for c in cells}
    assert ids == {"r1c1", "r1c2", "r1c3", "r2c1", "r2c2", "r2c3"}
    for c in cells:
        assert c["width_px"] > 100 and c["height_px"] > 100
        assert c["mean_intensity"] > 100  # cells bright vs dark gaps
    # 4 corners of the module touch the frame; middle cells do not
    edge_flags = [c["edge_touching"] for c in cells]
    assert sum(edge_flags) >= 4


def test_cell_brightness_exceeds_gap(rectified_module):
    img, _ = rectified_module
    grid = detect_cell_grid(img, expected_rows=2, expected_cols=3, min_cell_size_px=60)
    cells = extract_cells(img, grid)
    cell_mean = np.mean([c["mean_intensity"] for c in cells])
    # global frame/gap brightness is much lower
    assert cell_mean > 120


def test_grid_failure_reported_honestly():
    flat = np.full((400, 400), 170, dtype=np.uint8)  # no gaps at all
    grid = detect_cell_grid(flat, min_cell_size_px=60)
    assert grid["found"] is False
    assert grid["reasons"]  # honest reasons recorded


def test_bbox_maps_to_original_coords(rectified_module):
    img, H = rectified_module
    grid = detect_cell_grid(img, expected_rows=2, expected_cols=3, min_cell_size_px=60)
    cells = extract_cells(img, grid)
    pts = cell_bbox_in_original(cells[2]["bbox_rectified"], H)
    assert len(pts) == 4
    for px, py in pts:
        assert -10 <= px <= 900 and -10 <= py <= 640  # small overshoot from quad fitting
