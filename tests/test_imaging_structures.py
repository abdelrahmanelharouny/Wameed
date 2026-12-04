"""Busbar/finger structure detection tests (ontology A02/A03, synthetic ground truth)."""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.structures import detect_metallization
from wameed.imaging.synthetic import synthetic_cell


def test_busbars_and_fingers_on_clean_cell():
    cell = synthetic_cell(300, n_busbars=3, n_fingers=14, seed=1)
    res = detect_metallization(cell)
    assert res["observed"] is True
    assert res["busbars"]["n"] == 3
    spacing = res["busbars"]["spacing"]
    assert spacing is not None and abs(spacing["mean"] - 75.0) < 6 and spacing["std"] < 6
    assert res["fingers"]["n"] >= 10  # fingers are 1px; some may merge at edges


def test_width_split_recorded():
    cell = synthetic_cell(300, n_busbars=2, n_fingers=10, seed=2)
    res = detect_metallization(cell)
    assert res["width_split_note"].startswith("auto")
    assert res["busbars"]["n"] == 2


def test_fixed_width_threshold_supported():
    cell = synthetic_cell(300, n_busbars=3, n_fingers=14, seed=1)
    res = detect_metallization(cell, min_busbar_width_px=6)
    assert res["min_busbar_width_px"] == 6
    assert "fixed" in res["width_split_note"]
    assert res["busbars"]["n"] == 3


def test_diagonal_crack_fragments_fingers():
    """A diagonal crack crossing fingers produces shorter line components."""
    cell = synthetic_cell(300, n_busbars=3, n_fingers=14,
                          crack=(40, 20, 260, 280), seed=3)
    res = detect_metallization(cell)
    assert res["fingers"]["n_short_fragments"] >= 1
    # honest evidence note present
    assert "C02" in res["fingers"]["note"]


def test_ontology_classes_tagged():
    cell = synthetic_cell(300, seed=4)
    res = detect_metallization(cell)
    assert res["busbars"]["ontology_class"] == "A02_busbar"
    assert res["fingers"]["ontology_class"] == "A03_finger"


def test_orientation_assumption_recorded():
    cell = synthetic_cell(300, seed=5)
    res = detect_metallization(cell)
    assert "metallization lines" in res["orientation_assumption"]


def test_flat_image_reports_no_lines():
    flat = np.full((200, 200), 170, dtype=np.uint8)
    res = detect_metallization(flat)
    assert res["busbars"]["n"] == 0 and res["fingers"]["n"] == 0
