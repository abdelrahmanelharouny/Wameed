"""Phase 4.1 coordinate reference system tests (Workstream 2, P41-004/005/006).

Proves the four-frame chain (ORIGINAL -> RECTIFIED -> CELL -> CROP) with real
homographies, translations, refusal-on-invalid behavior and JSON-safe
serialization.
"""
from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from wameed.imaging.coordinates import (
    CoordinateTransform,
    component_coordinate_record,
    matrix_to_lists,
)
from wameed.imaging.geometry import rectify
from wameed.imaging.synthetic import apply_perspective, synthetic_module


@pytest.fixture
def rectified_record():
    mod = synthetic_module(rows=2, cols=3, seed=31)
    warped, corners = apply_perspective(mod, strength=0.08, seed=31)
    return rectify(warped, corners, (900, 600)), warped


def test_transform_valid_maps_and_roundtrips(rectified_record):
    (res, _), _unused = rectified_record, None
    H = res["homography"]["matrix"]
    t = CoordinateTransform(H)
    assert t.is_valid
    pts = np.array([[450.0, 300.0], [100.0, 100.0]])
    fwd = t.map_points(pts)
    back = t.map_points(fwd, inverse=True)
    assert np.linalg.norm(back - pts, axis=1).max() < 1e-6
    assert t.roundtrip_error_px(pts) < 1e-6


def test_transform_refuses_when_unavailable_or_invalid():
    t_none = CoordinateTransform(None)  # no rectification ever ran
    assert t_none.status == "unavailable" and not t_none.is_valid
    with pytest.raises(ValueError, match="refused"):
        t_none.map_points(np.zeros((1, 2)))
    # singular matrix -> invalid, mappings refused
    t_bad = CoordinateTransform(np.zeros((3, 3)))
    assert t_bad.status == "invalid"
    with pytest.raises(ValueError, match="refused"):
        t_bad.map_points(np.array([[1.0, 1.0]]))


def test_matrix_serialization_json_safe():
    H = np.array([[1.0, 0.0, 2.5], [0.0, 1.0, -3.0], [0.001, 0.0, 1.0]])
    as_lists = matrix_to_lists(H)
    assert isinstance(as_lists, list) and len(as_lists) == 3
    assert json.dumps({"H": as_lists})  # strict JSON serializable


def test_component_record_full_chain_with_homography(rectified_record):
    res, _ = rectified_record
    H = res["homography"]["matrix"]
    transform = CoordinateTransform(H)
    crop_bbox = [10, 20, 30, 40]           # component inside the interior crop
    crop_offset = (7, 9)                   # interior crop origin within the cell
    cell_bbox = [100, 50, 400, 300]        # host cell bbox in the rectified frame
    rec = component_coordinate_record(crop_bbox, crop_offset, cell_bbox, transform)
    assert rec["coordinate_status"] == "full_chain"
    frames = rec["frames"]
    # CROP -> CELL: pure translation by the recorded offset
    assert frames["cell_local"] == [17, 29, 30, 40]
    # CELL -> RECTIFIED: cell origin + cell-local position
    assert frames["rectified_module"] == [117, 79, 30, 40]
    # RECTIFIED -> ORIGINAL: perspective polygon of the bbox corners
    poly = frames["original_module"]["polygon_xy"]
    assert len(poly) == 4
    expected = cv2.perspectiveTransform(
        np.array([[[117.0, 79.0], [147.0, 79.0], [147.0, 119.0], [117.0, 119.0]]]),
        np.linalg.inv(H)).reshape(-1, 2)
    for (px, py), (qx, qy) in zip(poly, expected):
        assert abs(px - qx) < 0.02 and abs(py - qy) < 0.02


def test_component_record_stops_at_rectified_without_transform():
    rec = component_coordinate_record([5, 5, 10, 10], (3, 4), [0, 0, 200, 200], None)
    assert rec["coordinate_status"] == "crop_cell_rectified"
    assert rec["frames"]["cell_local"] == [8, 9, 10, 10]
    assert rec["frames"]["rectified_module"] == [8, 9, 10, 10]
    assert rec["frames"]["original_module"]["polygon_xy"] is None
    assert "no valid rectification transform" in rec["frames"]["original_module"]["reason"]


def test_component_record_crop_only_without_cell_bbox():
    rec = component_coordinate_record([5, 5, 10, 10], (3, 4), None, None)
    assert rec["coordinate_status"] == "crop_only"
    assert "rectified_module" not in rec["frames"]
    assert "original_module" not in rec["frames"]


def test_component_record_refuses_faked_mapping_on_invalid_transform():
    t_bad = CoordinateTransform(np.zeros((3, 3)))
    rec = component_coordinate_record([5, 5, 10, 10], (0, 0), [0, 0, 200, 200], t_bad)
    assert rec["coordinate_status"] == "crop_cell_rectified"
    assert rec["frames"]["original_module"]["polygon_xy"] is None
    assert rec["frames"]["original_module"]["reason"] == "transform invalid"



def test_explicit_valid_status_cannot_override_singular_matrix():
    transform = CoordinateTransform(np.zeros((3, 3)), status="valid")
    assert transform.status == "invalid"
    assert not transform.is_valid
    with pytest.raises(ValueError, match="refused"):
        transform.map_points(np.array([[1.0, 1.0]]))


def test_valid_status_without_matrix_is_unavailable():
    transform = CoordinateTransform(None, status="valid")
    assert transform.status == "unavailable"
    assert not transform.is_valid
