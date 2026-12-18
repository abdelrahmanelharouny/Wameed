from __future__ import annotations

import pytest

from wameed.imaging.reference_validation import (
    ReferenceValidationError,
    box_iou,
    load_reference_validation_manifest,
    match_boxes,
)


def test_box_iou_exact_partial_and_disjoint():
    assert box_iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0
    assert box_iou([0, 0, 10, 10], [5, 0, 10, 10]) == pytest.approx(1 / 3)
    assert box_iou([0, 0, 10, 10], [20, 20, 2, 2]) == 0.0


def test_match_boxes_is_one_to_one_and_reports_false_positives():
    result = match_boxes(
        predicted=[[0, 0, 10, 10], [1, 1, 10, 10], [30, 30, 4, 4]],
        reference=[[0, 0, 10, 10]],
        iou_threshold=0.5,
    )
    assert result["tp"] == 1
    assert result["fp"] == 2
    assert result["fn"] == 0
    assert result["precision"] == pytest.approx(1 / 3)
    assert result["recall"] == 1.0


def test_reference_validator_refuses_synthetic_evidence_class(tmp_path):
    manifest = {
        "schema_version": "wameed.imaging-reference-validation.v1",
        "evidence_class": "synthetic",
    }
    path = tmp_path / "manifest.json"
    import json
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ReferenceValidationError, match="real_camera_reference"):
        load_reference_validation_manifest(path)


def test_box_matching_maximizes_match_count_before_greedy_best_iou():
    result = match_boxes(
        predicted=[
            [0, 0, 14, 10],  # overlaps both references at IoU >= 0.5
            [0, 0, 6, 10],   # overlaps only the first reference at IoU >= 0.5
        ],
        reference=[
            [0, 0, 10, 10],
            [5, 0, 10, 10],
        ],
        iou_threshold=0.5,
    )
    assert result["tp"] == 2
    assert result["fp"] == 0
    assert result["fn"] == 0


def test_box_matching_rejects_invalid_iou_threshold():
    with pytest.raises(ValueError, match="iou_threshold"):
        match_boxes([], [], iou_threshold=1.1)


def test_reference_manifest_requires_hex_sha256(tmp_path):
    import json
    from PIL import Image

    image_path = tmp_path / "cell.png"
    Image.new("L", (32, 32), color=100).save(image_path)
    manifest = {
        "schema_version": "wameed.imaging-reference-validation.v1",
        "evidence_class": "real_camera_reference",
        "reference_set_id": "bad-hash",
        "camera_profile_id": "camera-a",
        "annotation_protocol": "protocol-1",
        "acceptance": {
            "min_busbar_f1": 0.8,
            "min_finger_f1": 0.8,
            "max_geometry_error_px": 2.0,
            "min_geometry_pass_rate": 0.8,
            "iou_threshold": 0.5,
        },
        "required_kinds": ["cell"],
        "samples": [{
            "sample_id": "cell-1",
            "capture_group_id": "group-1",
            "image_path": "cell.png",
            "sha256": "z" * 64,
            "kind": "cell",
            "annotations": {"busbars": [], "fingers": []},
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ReferenceValidationError, match="lowercase SHA-256"):
        load_reference_validation_manifest(path)
