"""Visualization utilities tests (PIL-only panels)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.synthetic import synthetic_module
from wameed.imaging.visualize import (
    before_after_panel,
    grid_overlay,
    quality_panel,
    structure_overlay,
)


def test_grid_overlay_draws_cells():
    img = synthetic_module(rows=2, cols=3, seed=1)
    cells = [
        {"cell_id": "r1c1", "bbox_rectified": [10, 10, 100, 100], "edge_touching": False},
        {"cell_id": "r1c2", "bbox_rectified": [110, 10, 200, 100], "edge_touching": True},
    ]
    out = grid_overlay(img, cells)
    assert out.size == (img.shape[1], img.shape[0])
    assert out.getpixel((10, 10)) != (int(img[10, 10]),) * 3  # border drawn


def test_structure_overlay_lines():
    img = np.full((100, 100), 100, dtype=np.uint8)
    out = structure_overlay(img, busbar_x=[25, 75], finger_x=[50])
    assert out.size == (100, 100)
    assert out.getpixel((25, 50)) == (60, 120, 255)
    assert out.getpixel((50, 50)) == (255, 170, 40)


def test_before_after_panel_shared_scale():
    a = np.full((40, 40), 100, dtype=np.uint8)
    b = np.full((40, 40), 180, dtype=np.uint8)
    panel = before_after_panel(a, b)
    assert panel.size == (92, 58)


def test_quality_panel_renders_status():
    panel = quality_panel({"status": "RETAKE", "metrics": {"saturation_ratio": 0.5},
                           "reasons": ["too bright"]})
    assert panel.size == (420, 150)


def test_panels_do_not_mutate_inputs():
    img = synthetic_module(rows=1, cols=1, seed=2)
    snapshot = img.copy()
    grid_overlay(img, [])
    structure_overlay(img, [10], [20])
    assert (img == snapshot).all()
