"""Phase 6 reviewed multi-class and mask-derived detection baselines."""

from .coco import (
    COCOAnnotationError,
    COCOBBoxDataset,
    PHASE6_CLASSES,
    evaluate_multiclass_detection,
    split_by_specimen_group,
)
from .msps import MSPSDataError, MSPSDetectionDataset, extract_component_boxes
from .metrics import evaluate_binary_detection

__all__ = [
    "COCOAnnotationError",
    "COCOBBoxDataset",
    "MSPSDataError",
    "MSPSDetectionDataset",
    "PHASE6_CLASSES",
    "evaluate_binary_detection",
    "evaluate_multiclass_detection",
    "extract_component_boxes",
    "split_by_specimen_group",
]
