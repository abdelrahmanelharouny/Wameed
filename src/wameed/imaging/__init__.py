"""Wameed imaging: Phase 4 — image quality gates & classical CV baseline.

Implements master reference §12 stages 0–2 (classical, no learned components):
- Stage 0: input validation (``io``) + quality gates (``quality``)
- Stage 1: enhancement/denoising ops (``enhance``) — source-preserving
- Stage 2: module rectification (``geometry``), cell grid (``grid``),
  busbar/finger structures (``structures``)
- Phase 5 prep: classical features (``features``)
- Configurable pipeline + processing reports (``pipeline``, ``report``)

Honesty rules (binding):
- Dataset cell-level images are NEVER re-rectified.
- Source arrays are immutable; ops return new arrays + records.
- Quality thresholds ship as documented placeholders until calibrated from a
  reference capture set (master §8.3).
- Structure detection reports observed candidates only (ontology A02/A03);
  electrical states (C06) are out of scope here.
"""
from .enhance import OPS, apply_op, crack_preservation
from .features import extract_features
from .geometry import detect_module_boundary, estimate_homography, rectify
from .grid import cell_bbox_in_original, detect_cell_grid, extract_cells
from .io import (
    ImageProvenance,
    ImageValidationError,
    ValidatedImage,
    load_image,
    to_grayscale_u8,
    validate_array,
)
from .pipeline import ImagingPipeline, load_pipeline_config, run_file
from .quality import DEFAULT_THRESHOLDS, QualityReport, assess_quality, compute_quality_metrics
from .report import ProcessingReport, StageRecord, timed_stage
from .structures import detect_busbars, detect_fingers, detect_metallization

__all__ = [
    "load_image", "validate_array", "to_grayscale_u8",
    "ImageValidationError", "ImageProvenance", "ValidatedImage",
    "assess_quality", "compute_quality_metrics", "QualityReport", "DEFAULT_THRESHOLDS",
    "apply_op", "crack_preservation", "OPS",
    "detect_module_boundary", "estimate_homography", "rectify",
    "detect_cell_grid", "extract_cells", "cell_bbox_in_original",
    "detect_busbars", "detect_fingers", "detect_metallization",
    "extract_features",
    "ImagingPipeline", "load_pipeline_config", "run_file",
    "ProcessingReport", "StageRecord", "timed_stage",
]
