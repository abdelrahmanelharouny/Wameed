"""Phase 4.1 structure detection tests (Workstream 2.4/4.4, P41-006/012).

Covers coordinate restoration through the CROP -> CELL -> RECTIFIED -> ORIGINAL
chain and the detection-quality tagging (validated/candidate/ambiguous) — with
the ontology rule enforced: quality labels never assert electrical states.
"""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging.coordinates import CoordinateTransform
from wameed.imaging.structures import (
    QUALITY_AMBIGUOUS,
    QUALITY_CANDIDATE,
    QUALITY_VALIDATED,
    detect_metallization,
)
from wameed.imaging.synthetic import synthetic_cell


def _identity_transform():
    return CoordinateTransform(np.eye(3))


def test_component_coordinates_restored_through_all_frames():
    cell = synthetic_cell(300, seed=61)
    crop_offset = (7, 9)
    cell_bbox = [100, 50, 260, 260]
    res = detect_metallization(cell, crop_offset=crop_offset,
                               cell_bbox_rectified=cell_bbox,
                               coordinate_transform=_identity_transform())
    assert res["coordinate_restoration"]["original_mapping_claimed"] is True
    for group in (res["busbars"]["records"], res["fingers"]["records"]):
        assert group, "expected detected lines"
        for comp in group:
            coords = comp["coordinates"]
            assert coords["coordinate_status"] == "full_chain"
            cx, cy, cw, ch = coords["bbox_crop"]
            # CROP -> CELL: exact recorded offset
            assert coords["frames"]["cell_local"] == [cx + 7, cy + 9, cw, ch]
            # CELL -> RECTIFIED: host cell origin
            assert coords["frames"]["rectified_module"] == \
                [100 + cx + 7, 50 + cy + 9, cw, ch]
            # RECTIFIED -> ORIGINAL: identity homography keeps values
            poly = coords["frames"]["original_module"]["polygon_xy"]
            rx, ry = 100 + cx + 7, 50 + cy + 9
            assert poly[0] == [rx, ry] and poly[2] == [rx + cw, ry + ch]


def test_component_coordinates_without_transform_do_not_fake_original():
    cell = synthetic_cell(300, seed=62)
    res = detect_metallization(cell, crop_offset=(5, 5),
                               cell_bbox_rectified=[0, 0, 300, 300])
    comp = res["busbars"]["records"][0]
    coords = comp["coordinates"]
    assert coords["coordinate_status"] == "crop_cell_rectified"
    assert coords["frames"]["original_module"]["polygon_xy"] is None
    assert "not claimed" in coords["frames"]["original_module"]["reason"] or \
        "no valid" in coords["frames"]["original_module"]["reason"]


def test_component_coordinates_crop_only_without_cell_bbox():
    cell = synthetic_cell(300, seed=63)
    res = detect_metallization(cell, crop_offset=(5, 5))
    comp = res["fingers"]["records"][0]
    assert comp["coordinates"]["coordinate_status"] == "crop_only"


def test_detection_quality_tags_on_clean_cell():
    """Clean strong full-span busbars are 'validated'; the split is recorded
    with quality summaries per class."""
    cell = synthetic_cell(300, n_busbars=3, n_fingers=14, seed=64)
    res = detect_metallization(cell)
    bus = res["busbars"]
    assert bus["n"] == 3
    assert QUALITY_VALIDATED in bus["quality_summary"]
    assert bus["quality_summary"]["validated"] >= 2
    assert set(bus["quality_summary"]) == {"validated", "candidate", "ambiguous"}
    assert all("detection_quality" in r for r in bus["records"])


def test_fragments_are_ambiguous_not_validated():
    """Fragmented fingers (crack evidence) must be tagged ambiguous —
    fragmentation is never promoted to a validated observation."""
    cell = synthetic_cell(300, n_busbars=3, n_fingers=14,
                          crack=(40, 20, 260, 280), seed=65)
    res = detect_metallization(cell)
    fragments = [f for f in res["fingers"]["records"]
                 if f["height_px"] < 0.9 * 300]
    assert fragments, "expected fragmented fingers"
    assert all(f["detection_quality"] in (QUALITY_AMBIGUOUS, QUALITY_CANDIDATE)
               for f in fragments)
    assert any(f["detection_quality"] == QUALITY_AMBIGUOUS for f in fragments)
    assert res["fingers"]["n_short_fragments"] >= 1


def test_quality_labels_never_assert_electrical_state():
    cell = synthetic_cell(300, seed=66)
    res = detect_metallization(cell)
    note = res["detection_quality_note"]
    assert "OBSERVED" in note.upper()
    assert "electrical state" in note.lower()


def test_response_contrast_recorded_per_component():
    cell = synthetic_cell(300, seed=67)
    res = detect_metallization(cell)
    for group in (res["busbars"]["records"], res["fingers"]["records"]):
        for comp in group:
            assert comp["response_contrast_ratio"] >= 1.0
            assert comp["mean_response"] > 0
