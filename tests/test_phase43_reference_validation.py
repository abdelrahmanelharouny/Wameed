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
