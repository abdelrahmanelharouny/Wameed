from __future__ import annotations

import numpy as np
import pytest

from wameed.validation.faults import AVAILABLE_IMAGE_FAULTS, inject_image_fault
from wameed.validation.metrics import (
    MetricsContractError,
    binary_detection_metrics,
    binary_segmentation_metrics,
    classification_calibration_metrics,
    classification_metrics,
    detection_dataset_metrics,
    evaluate_prediction_manifest,
)
from wameed.validation.ood import calibrate_ood_threshold, evaluate_ood


def test_classification_metrics_expose_false_positive_and_false_negative_counts():
    result = classification_metrics(
        ["healthy", "crack", "healthy", "crack"],
        ["crack", "crack", "healthy", "healthy"],
        labels=["healthy", "crack"],
        sample_ids=["s1", "s2", "s3", "s4"],
    )
    assert result["accuracy"] == 0.5
    assert result["per_class"]["crack"]["fp"] == 1
    assert result["per_class"]["crack"]["fn"] == 1
    assert result["per_class"]["crack"]["false_positive_rate"] == 0.5
    assert result["per_class"]["crack"]["false_negative_rate"] == 0.5


def test_classification_metrics_reject_duplicate_sample_ids():
    with pytest.raises(MetricsContractError, match="unique"):
        classification_metrics(
            ["a", "b"], ["a", "b"], labels=["a", "b"], sample_ids=["same", "same"]
        )


def test_classification_calibration_reports_brier_and_ece():
    result = classification_calibration_metrics(
        ["healthy", "crack", "crack"],
        [[0.9, 0.1], [0.2, 0.8], [0.4, 0.6]],
        labels=["healthy", "crack"],
        sample_ids=["a", "b", "c"],
        bins=5,
    )
    assert result["sample_count"] == 3
    assert result["multiclass_brier_score"] >= 0
    assert 0 <= result["top_label_expected_calibration_error"] <= 1


def test_prediction_manifest_scores_only_test_and_rejects_specimen_leakage():
    payload = {
        "schema_version": "wameed.predictions.v1",
        "task": "classification",
        "model_id": "demo-model",
        "checkpoint_sha256": "a" * 64,
        "dataset_id": "demo-dataset",
        "dataset_manifest_sha256": "b" * 64,
        "split_manifest_sha256": "c" * 64,
        "labels": ["healthy", "crack"],
        "samples": [
            {"sample_id": "tr-1", "specimen_id": "spec-1", "split": "train",
             "y_true": "healthy", "y_pred": "healthy"},
            {"sample_id": "val-1", "specimen_id": "spec-2", "split": "validation",
             "y_true": "crack", "y_pred": "crack"},
            {"sample_id": "test-1", "specimen_id": "spec-3", "split": "test",
             "y_true": "crack", "y_pred": "healthy"},
            {"sample_id": "test-2", "specimen_id": "spec-4", "split": "test",
             "y_true": "healthy", "y_pred": "healthy"},
        ],
    }
    result = evaluate_prediction_manifest(payload)
    assert result["test"]["sample_count"] == 2
    assert result["training_validation_and_ood_samples_excluded"] == 2
    assert result["test"]["per_class"]["crack"]["fn"] == 1

    leaking = {**payload, "samples": payload["samples"] + [
        {"sample_id": "test-3", "specimen_id": "spec-1", "split": "test",
         "y_true": "healthy", "y_pred": "healthy"}
    ]}
    with pytest.raises(MetricsContractError, match="cross split"):
        evaluate_prediction_manifest(leaking)


def test_prediction_manifest_rejects_missing_split_manifest_digest():
    payload = {
        "schema_version": "wameed.predictions.v1",
        "task": "classification",
        "model_id": "demo",
        "checkpoint_sha256": "a" * 64,
        "dataset_id": "dataset",
        "dataset_manifest_sha256": "b" * 64,
        "labels": ["a", "b"],
        "samples": [],
    }
    with pytest.raises(MetricsContractError, match="split_manifest_sha256"):
        evaluate_prediction_manifest(payload)


def test_detection_metrics_match_one_to_one_and_count_duplicate_false_positive():
    result = binary_detection_metrics(
        ground_truth=[[0, 0, 10, 10]],
        predictions=[[0, 0, 10, 10], [0, 0, 10, 10]],
        confidences=[0.9, 0.8],
        iou_threshold=0.5,
    )
    assert result["tp"] == 1
    assert result["fp"] == 1
    assert result["fn"] == 0
    assert result["false_positives_per_image"] == 1.0


def test_detection_dataset_never_matches_across_images():
    result = detection_dataset_metrics([
        {"sample_id": "image-a", "ground_truth_boxes": [[0, 0, 10, 10]],
         "predicted_boxes": [], "confidences": []},
        {"sample_id": "image-b", "ground_truth_boxes": [],
         "predicted_boxes": [[0, 0, 10, 10]], "confidences": [0.9]},
    ])
    assert result["tp"] == 0
    assert result["fp"] == 1
    assert result["fn"] == 1
    assert result["false_positives_per_image"] == 0.5


def test_detection_metrics_reject_degenerate_boxes():
    with pytest.raises(MetricsContractError, match="positive width"):
        binary_detection_metrics([[0, 0, 0, 2]], [])


def test_segmentation_metrics_report_false_positive_and_false_negative_pixels():
    actual = np.array([[1, 0], [1, 0]], dtype=bool)
    predicted = np.array([[1, 1], [0, 0]], dtype=bool)
    result = binary_segmentation_metrics(actual, predicted)
    assert result["tp"] == 1
    assert result["fp"] == 1
    assert result["fn"] == 1
    assert result["iou"] == pytest.approx(1 / 3)
    assert result["false_positive_rate"] == pytest.approx(0.5)


def test_ood_threshold_is_fit_only_on_validation_scores():
    calibrated = calibrate_ood_threshold(
        [0.1, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6],
        target_false_positive_rate=0.1,
    )
    scored = evaluate_ood(
        [0.2, 0.4, 0.65],
        [0.55, 0.7, 0.9],
        threshold=calibrated["threshold"],
    )
    assert calibrated["calibration_split"] == "validation_only"
    assert scored["threshold_source"] == "frozen_validation_only"
    assert scored["false_positives"] == 1
    assert scored["false_negatives"] == 1


@pytest.mark.parametrize("fault", AVAILABLE_IMAGE_FAULTS)
def test_fault_injection_is_deterministic_and_does_not_mutate_source(fault):
    image = np.full((40, 50), 220, dtype=np.uint8)
    original = image.copy()
    left = inject_image_fault(image, fault, severity=0.3, seed=7)
    right = inject_image_fault(image, fault, severity=0.3, seed=7)
    assert np.array_equal(left, right)
    assert np.array_equal(image, original)
    assert left.shape == image.shape
    assert left.dtype == image.dtype
    assert not np.array_equal(left, image)


def test_fault_injection_rejects_invalid_dtype_and_severity():
    with pytest.raises(ValueError, match="uint8 and uint16"):
        inject_image_fault(np.ones((10, 10), dtype=np.float32), "brightness_drop")
    with pytest.raises(ValueError, match="severity"):
        inject_image_fault(np.ones((10, 10), dtype=np.uint8), "brightness_drop", severity=0)
