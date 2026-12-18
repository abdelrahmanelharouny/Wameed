"""Wameed imaging: Phase 4 + 4.1 — image quality gates & classical CV baseline.

Implements master reference §12 stages 0–2 (classical, no learned components):
- Stage 0: input validation (``io``) + quality gates (``quality``)
- Stage 1: enhancement/denoising ops (``enhance``) — source-preserving
- Stage 2: module rectification (``geometry``), cell grid (``grid``),
  busbar/finger structures (``structures``)
- Coordinate reference system (``coordinates``) — Phase 4.1 traceability
- Failure classification & stage policy (``errors``) — Phase 4.1
- Phase 5 prep: classical features (``features``)
- Configurable pipeline + processing reports (``pipeline``, ``report``)

Honesty rules (binding):
- Dataset cell-level images are NEVER re-rectified.
- Source arrays are immutable; ops return new arrays + records.
- Quality thresholds ship as documented placeholders until calibrated from a
  reference capture set (master §8.3).
- Structure detection reports observed candidates only (ontology A02/A03);
  electrical states (C06) are out of scope here.
- Enhancement outputs propagate into downstream stages; quality always reads
  the pre-enhancement canonical image (Phase 4.1, D-014).
- uint16 conversion follows the explicit fixed-range intensity policy; the
  historical observed-max normalization is retired (Phase 4.1, D-015).
- Original-module coordinates are claimed only when the full transformation
  chain is valid (Phase 4.1, D-016).
"""
from . import errors
from .calibration import (
    CalibrationError,
    calibrate_quality_thresholds,
    load_calibration_profile,
    load_reference_capture_manifest,
)
from .reference_validation import (
    ReferenceValidationError,
    box_iou,
    match_boxes,
    validate_imaging_reference_set,
)
from .coordinates import CoordinateTransform, component_coordinate_record
from .enhance import OPS, apply_op, array_characteristics, crack_preservation, validate_ops
from .errors import PipelineFailure
from .features import (
    DEFAULT_FEATURE_PARAMS,
    FeatureConfigError,
    expected_feature_length,
    extract_features,
    resolve_feature_params,
    validate_feature_compatibility,
)
from .geometry import (
    GeometryError,
    detect_module_boundary,
    estimate_homography,
    rectify,
    validate_homography_points,
)
from .grid import cell_bbox_in_original, detect_cell_grid, extract_cells
from .io import (
    DEFAULT_INTENSITY_POLICY,
    ImageProvenance,
    ImageValidationError,
    IntensityPolicy,
    ValidatedImage,
    convert_to_grayscale,
    load_image,
    to_grayscale_u8,
    validate_array,
)
from .pipeline import ImageState, ImagingPipeline, load_pipeline_config, run_file
from .quality import DEFAULT_THRESHOLDS, QualityReport, assess_quality, compute_quality_metrics
from .report import ProcessingReport, StageRecord, timed_stage
from .structures import detect_busbars, detect_fingers, detect_metallization

__all__ = [
    "load_image", "validate_array", "to_grayscale_u8", "convert_to_grayscale",
    "IntensityPolicy", "DEFAULT_INTENSITY_POLICY",
    "ImageValidationError", "ImageProvenance", "ValidatedImage",
    "assess_quality", "compute_quality_metrics", "QualityReport", "DEFAULT_THRESHOLDS",
    "apply_op", "crack_preservation", "OPS", "validate_ops", "array_characteristics",
    "detect_module_boundary", "estimate_homography", "rectify", "validate_homography_points",
    "GeometryError",
    "detect_cell_grid", "extract_cells", "cell_bbox_in_original",
    "detect_busbars", "detect_fingers", "detect_metallization",
    "extract_features", "resolve_feature_params", "validate_feature_compatibility",
    "expected_feature_length", "FeatureConfigError", "DEFAULT_FEATURE_PARAMS",
    "ImagingPipeline", "ImageState", "load_pipeline_config", "run_file",
    "ProcessingReport", "StageRecord", "timed_stage",
    "CoordinateTransform", "component_coordinate_record",
    "PipelineFailure", "errors",
    "CalibrationError", "calibrate_quality_thresholds", "load_calibration_profile",
    "load_reference_capture_manifest", "ReferenceValidationError",
    "box_iou", "match_boxes", "validate_imaging_reference_set",
]
