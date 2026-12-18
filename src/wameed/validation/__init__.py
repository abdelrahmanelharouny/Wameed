"""End-to-end validation metrics, OOD calibration and controlled fault injection."""

from .faults import AVAILABLE_IMAGE_FAULTS, inject_image_fault
from .metrics import (
    MetricsContractError,
    binary_detection_metrics,
    binary_segmentation_metrics,
    classification_calibration_metrics,
    classification_metrics,
    detection_dataset_metrics,
    evaluate_prediction_manifest,
)
from .ood import calibrate_ood_threshold, evaluate_ood

__all__ = [
    "MetricsContractError",
    "classification_metrics",
    "classification_calibration_metrics",
    "binary_detection_metrics",
    "detection_dataset_metrics",
    "binary_segmentation_metrics",
    "evaluate_prediction_manifest",
    "calibrate_ood_threshold",
    "evaluate_ood",
    "AVAILABLE_IMAGE_FAULTS",
    "inject_image_fault",
]
