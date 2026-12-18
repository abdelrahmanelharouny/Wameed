"""Phase 6 binary defect-region detection baselines."""

from .msps import MSPSDataError, MSPSDetectionDataset, extract_component_boxes
from .metrics import evaluate_binary_detection

__all__ = [
    "MSPSDataError",
    "MSPSDetectionDataset",
    "extract_component_boxes",
    "evaluate_binary_detection",
]
