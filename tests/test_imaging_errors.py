"""Phase 4.1 failure classification & stage policy tests (Workstream 5, P41-013/014).

Proves the executable failure policy end-to-end through the real pipeline:
- which failures terminate, which degrade,
- partial results are explicit and list invalidated outputs,
- unexpected exceptions are recorded AND re-raised (never hidden).
"""
from __future__ import annotations


import numpy as np
import pytest

import wameed.imaging.pipeline as pipeline_module
from wameed.imaging import ImagingPipeline, load_pipeline_config, run_file
from wameed.imaging.errors import (
    E201_ENHANCEMENT,
    E301_GEOMETRY,
    E302_GRID,
    E401_FEATURES,
    E999_INTERNAL,
    PipelineFailure,
)
from wameed.imaging.geometry import GeometryError
from wameed.imaging.io import validate_array
from wameed.imaging.report import STATUS_FAILED, STATUS_PARTIAL
from wameed.imaging.synthetic import synthetic_cell, synthetic_module


def validate_arr(arr, image_id=None):
    return validate_array(arr, image_id or f"t_{arr.shape[0]}x{arr.shape[1]}")


# ------------------------------------------------- E201 enhancement failure
def test_enhancement_failure_degrades_but_continues(monkeypatch):
    """A failing enhancement op must NOT abort the run: downstream continues
    on the un-enhanced canonical source and the report says so.

    Inject the failure at the enhancement boundary so the regression is
    independent of OpenCV's version-specific kernel-size behavior.
    """
    def boom(*args, **kwargs):
        raise RuntimeError("synthetic enhancement failure")

    monkeypatch.setattr(pipeline_module, "apply_op", boom)
    cell = synthetic_cell(300, seed=71)
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    cfg["params"]["enhance"]["ops"] = [{"op": "median_blur", "params": {"ksize": 3}}]
    rep = ImagingPipeline(cfg).run(validate_arr(cell))
    assert rep.status == STATUS_PARTIAL
    codes = [e["code"] for e in rep.error_summary]
    assert E201_ENHANCEMENT in codes
    assert "enhance" in rep.partial_results["invalidated_outputs"]
    stage = rep.stage("enhance")
    assert stage.status == "error" and stage.error_code == E201_ENHANCEMENT
    assert stage.outputs == {} or "failed_op" not in stage.outputs
    # downstream still produced honest results on the canonical source
    assert rep.features["total_length"] > 0
    assert rep.stage("features").params["source"] == "canonical_grayscale"
    assert any("un-enhanced canonical source" in n or "enhancement" in n.lower()
               for n in rep.partial_results["degraded_notes"])


# ------------------------------------------------- E301 geometry failure
def test_geometry_failure_terminates_dependent_stages(monkeypatch):
    """Rectification failure must stop grid/structures/cell_features —
    continuing would risk mislocated evidence."""
    def boom(*args, **kwargs):
        raise GeometryError("homography estimation failed: singular")

    monkeypatch.setattr(pipeline_module, "rectify", boom)
    mod = synthetic_module(rows=2, cols=3, seed=72)
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    rep = ImagingPipeline(cfg).run(validate_arr(mod))
    assert rep.status == STATUS_PARTIAL
    codes = [e["code"] for e in rep.error_summary]
    assert E301_GEOMETRY in codes
    assert "rectify" in rep.partial_results["invalidated_outputs"]
    # dependent stages never ran
    run_names = [s.name for s in rep.stages]
    assert "grid" not in run_names and "cell_features" not in run_names
    assert any("stages not run after termination" in n
               for n in rep.partial_results["degraded_notes"])
    # earlier evidence preserved
    assert rep.stage("quality") is not None
    assert rep.stage("rectify").status == "error"


# ------------------------------------------------- E302 grid failure
def test_grid_failure_degrades_to_whole_image_structures():
    flat = np.full((600, 900), 170, dtype=np.uint8)
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    rep = ImagingPipeline(cfg).run(validate_arr(flat))
    assert rep.status == STATUS_PARTIAL
    codes = [e["code"] for e in rep.error_summary]
    assert E302_GRID in codes
    assert "cell_features" in rep.partial_results["invalidated_outputs"]
    # structures fell back to whole-image mode instead of inventing a grid
    assert rep.structures["mode"] == "whole_image"
    assert rep.cells == []


# ------------------------------------------------- E101 quality gate
def test_quality_retake_flags_review_without_invalidating():
    import cv2

    cell = synthetic_cell(300, seed=73)
    blurred = cv2.GaussianBlur(cell, (31, 31), 10)
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    rep = ImagingPipeline(cfg).run(validate_arr(blurred))
    assert rep.quality["status"] == "RETAKE"
    assert rep.needs_review is True
    assert rep.status == "complete"          # outputs all valid; verdict recorded
    codes = [e["code"] for e in rep.error_summary]
    assert "E101_QUALITY_GATE" in codes
    assert rep.features["total_length"] > 0  # processing continued


# ------------------------------------------------- E401 feature failure
def test_feature_failure_partial_and_recorded():
    cell = synthetic_cell(300, seed=74)
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    cfg["params"]["features"]["hog_pixels_per_cell"] = [400, 400]
    rep = ImagingPipeline(cfg).run(validate_arr(cell))
    assert rep.status == STATUS_PARTIAL
    codes = [e["code"] for e in rep.error_summary]
    assert E401_FEATURES in codes
    assert "features" in rep.partial_results["invalidated_outputs"]
    assert rep.features == {}


# ------------------------------------------------- E999 unexpected failure
def test_unexpected_exception_recorded_and_reraised(monkeypatch):
    def kaboom(*args, **kwargs):
        raise RuntimeError("disk cache corrupted")

    monkeypatch.setattr(pipeline_module, "assess_quality", kaboom)
    cell = synthetic_cell(300, seed=75)
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    with pytest.raises(PipelineFailure) as excinfo:
        ImagingPipeline(cfg).run(validate_arr(cell))
    assert excinfo.value.code == E999_INTERNAL
    assert isinstance(excinfo.value.__cause__, RuntimeError)
    report = excinfo.value.processing_report
    assert report.stage("quality").status == "error"
    assert report.stage("quality").error_code == E999_INTERNAL


# ------------------------------------------------- E002 input failures
def test_run_file_unsupported_is_failed_report():
    from pathlib import Path

    p = Path("/tmp/wameed_not_an_image.txt")
    p.write_text("nope")
    rep = run_file(p, "configs/imaging/elpv.yaml")
    assert rep.status == STATUS_FAILED
    assert rep.quality["status"] == "UNSUPPORTED_INPUT"
    assert rep.error_summary[0]["code"] == "E002_UNSUPPORTED_INPUT"
    assert rep.completion_state.startswith("processing failed")


def test_invalid_input_array_is_classified_e001():
    """A structurally invalid input that bypasses validate_array (defensive
    path) must produce a FAILED report with E001 — never downstream output."""
    cfg = {"pipeline": {"mode": "cell_level", "stages": ["validate", "quality"]},
           "params": {}}
    from wameed.imaging.io import ImageProvenance, ValidatedImage

    bad = np.full((16, 16), 170, dtype=np.float32)
    v = ValidatedImage(image=bad,
                       provenance=ImageProvenance(
                           image_id="bad", source_type="array", native_path=None,
                           sha256=None, width=16, height=16, native_mode="L",
                           bit_depth=8, channel_order="gray"))
    rep = ImagingPipeline(cfg).run(v)
    assert rep.status == STATUS_FAILED
    assert rep.error_summary[0]["code"] == "E001_INVALID_INPUT"



def test_all_cell_feature_failures_invalidate_cell_features_not_cell_features_alias(monkeypatch):
    def always_fail(params, image_shape):
        raise pipeline_module.FeatureConfigError("synthetic per-cell failure")

    monkeypatch.setattr(pipeline_module, "validate_feature_compatibility", always_fail)
    module = synthetic_module(rows=2, cols=3, seed=91)
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    rep = ImagingPipeline(cfg).run(validate_arr(module, "all-cell-features-fail"))

    assert rep.status == STATUS_PARTIAL
    assert rep.stage("cell_features").error_code == E401_FEATURES
    assert "cell_features" in rep.partial_results["invalidated_outputs"]
    assert "features" not in rep.partial_results["invalidated_outputs"]
