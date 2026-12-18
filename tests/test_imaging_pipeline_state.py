"""Phase 4.1 pipeline image-state tests (Workstream 1, P41-001/002/003).

These tests prove BEHAVIOR, not function existence:
- enhancement outputs propagate into downstream stages (the Phase 4 defect:
  the enhanced image was computed and then discarded),
- the original input remains bit-identical,
- ops execute in their configured order, each receiving the previous output,
- disabling enhancement preserves the un-enhanced processing behavior,
- cell-level and full-module feature extraction share one configuration
  contract and record the parameters actually used.
"""
from __future__ import annotations

import numpy as np
import pytest

from wameed.imaging import ImagingPipeline, load_pipeline_config
from wameed.imaging.enhance import OPS, apply_op
from wameed.imaging.errors import E401_FEATURES
from wameed.imaging.io import validate_array
from wameed.imaging.synthetic import synthetic_cell, synthetic_module


def validate_arr(arr, image_id=None):
    return validate_array(arr, image_id or f"t_{arr.shape[0]}x{arr.shape[1]}")


def _cell_config(tmp_path, *, enhance_ops=None, feature_overrides=None):
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    cfg["params"]["enhance"]["ops"] = enhance_ops or []
    if feature_overrides:
        cfg["params"]["features"].update(feature_overrides)
    return cfg


def _module_config(tmp_path, *, enhance_ops=None):
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    cfg["params"]["enhance"]["ops"] = enhance_ops or []
    # insert enhancement between quality and geometry (master conceptual flow:
    # quality -> enhancement -> geometry/features/analysis)
    cfg["pipeline"]["stages"] = ["validate", "quality", "enhance", "rectify",
                                 "grid", "structures", "cell_features"]
    return cfg


# ------------------------------------------------------- P41-001 propagation
def test_enhancement_propagates_into_features(tmp_path):
    """The Phase 4 defect: enhanced image computed then discarded. Features
    must differ when a contrast op is enabled vs disabled."""
    cell = synthetic_cell(300, seed=11)
    cfg_off = _cell_config(tmp_path)
    cfg_on = _cell_config(tmp_path, enhance_ops=[{"op": "clahe", "params": {"clip_limit": 3.0}}])
    rep_off = ImagingPipeline(cfg_off).run(validate_arr(cell))
    rep_on = ImagingPipeline(cfg_on).run(validate_arr(cell))
    enh = rep_on.stage("enhance")
    assert enh.outputs["downstream_source"] == "enhanced_working_image"
    assert enh.outputs["final_changed_pixels_ratio"] > 0
    # features actually consumed the enhanced image
    assert rep_on.features["vector_mean"] != rep_off.features["vector_mean"]
    assert rep_on.stage("features").params["source"] == "enhanced_working_image"
    assert rep_off.stage("features").params["source"] == "canonical_grayscale"


def test_enhancement_propagates_into_grid_and_cells(tmp_path):
    """Full-module mode: the grid stage must read the enhanced image, proven
    through the cell intensity statistics it records."""
    mod = synthetic_module(rows=2, cols=3, seed=12)
    cfg_off = _module_config(tmp_path)
    cfg_on = _module_config(tmp_path, enhance_ops=[{"op": "clahe", "params": {"clip_limit": 4.0}}])
    rep_off = ImagingPipeline(cfg_off).run(validate_arr(mod))
    rep_on = ImagingPipeline(cfg_on).run(validate_arr(mod))
    means_off = [c["mean_intensity"] for c in rep_off.cells]
    means_on = [c["mean_intensity"] for c in rep_on.cells]
    assert means_off != means_on, ("grid stage consumed the same image with and without "
                                   "enhancement — propagation broken")


def test_ops_execute_in_configured_order_with_chained_output(tmp_path):
    """Each op receives the previous op's output; history is complete and
    reproducible (input/output characteristics + params + duration)."""
    cell = synthetic_cell(300, seed=13)
    ops = [{"op": "clip_percentiles", "params": {"low_pct": 5, "high_pct": 95}},
           {"op": "median_blur", "params": {"ksize": 3}}]
    rep = ImagingPipeline(_cell_config(tmp_path, enhance_ops=ops)).run(validate_arr(cell))
    enh = rep.stage("enhance")
    assert enh.outputs["ops_applied"] == ["clip_percentiles", "median_blur"]
    records = enh.outputs["ops"]
    assert len(records) == 2
    for rec in records:
        assert rec["duration_ms"] >= 0
        assert set(rec["input_characteristics"]) >= {"shape", "dtype", "min", "max", "mean"}
        assert set(rec["output_characteristics"]) >= {"shape", "dtype", "mean"}
    # op 2 consumed op 1's output: its input stats equal op 1's output stats
    assert records[1]["input_characteristics"]["mean"] == \
        pytest.approx(records[0]["output_characteristics"]["mean"], abs=1e-6)
    # the recorded final output equals a manual re-application of the same chain
    # (characteristics are recorded rounded to 3 decimals by contract)
    out1, _ = apply_op("clip_percentiles", cell, low_pct=5, high_pct=95)
    out2, _ = apply_op("median_blur", out1, ksize=3)
    assert enh.outputs["output_characteristics"]["mean"] == \
        pytest.approx(round(float(out2.mean()), 3), abs=1e-6)
    assert enh.outputs["final_changed_pixels_ratio"] == \
        pytest.approx(round(float((out2 != cell).mean()), 4), abs=1e-4)


# ------------------------------------------------------- P41-002 immutability
def test_original_input_never_mutated_with_enhancement(tmp_path):
    cell = synthetic_cell(300, seed=14)
    v = validate_arr(cell, "immutable")
    snapshot = v.image.copy()
    cfg = _cell_config(tmp_path, enhance_ops=[{"op": "clahe"}, {"op": "unsharp_mask",
                                               "params": {"amount": 1.0}}])
    rep = ImagingPipeline(cfg).run(v)
    assert rep.stage("enhance").status == "ok"
    assert np.array_equal(v.image, snapshot)
    mod = synthetic_module(rows=2, cols=3, seed=15)
    v2 = validate_arr(mod, "immutable_mod")
    snap2 = v2.image.copy()
    ImagingPipeline(_module_config(tmp_path, enhance_ops=[{"op": "clahe"}])).run(v2)
    assert np.array_equal(v2.image, snap2)


def test_disabled_enhancement_preserves_canonical_behavior(tmp_path):
    """ops: [] must keep downstream on the canonical image (Phase 4 behavior)."""
    cell = synthetic_cell(300, seed=16)
    rep = ImagingPipeline(_cell_config(tmp_path)).run(validate_arr(cell))
    enh = rep.stage("enhance")
    assert enh.status == "skipped"
    assert "source preserved" in " ".join(enh.notes)
    assert rep.stage("features").params["source"] == "canonical_grayscale"


# ------------------------------------------- P41-003 feature config unification
def test_feature_config_shared_between_cell_and_module_paths(tmp_path):
    """One contract: non-default HOG/LBP params flow into BOTH paths and are
    recorded with the results (no hidden different defaults)."""
    overrides = {"hog_orientations": 5, "hog_pixels_per_cell": [10, 10],
                 "lbp_p": 4, "lbp_r": 2.0}
    cell = synthetic_cell(300, seed=17)
    rep_cell = ImagingPipeline(_cell_config(tmp_path, feature_overrides=overrides)) \
        .run(validate_arr(cell))
    feat = rep_cell.features
    assert feat["hog"]["orientations"] == 5
    assert feat["hog"]["pixels_per_cell"] == [10, 10]
    assert feat["lbp"]["P"] == 4
    assert feat["lbp"]["R"] == 2.0
    # feature length differs from the default contract (config actually used)
    default = ImagingPipeline(_cell_config(tmp_path)).run(validate_arr(cell)).features
    assert feat["total_length"] != default["total_length"]

    mod = synthetic_module(rows=2, cols=3, seed=18)
    rep_mod = ImagingPipeline(_module_config(tmp_path)).run(validate_arr(mod))
    per_cell = rep_mod.features["per_cell"]
    assert per_cell, "no per-cell features recorded"
    for summary in per_cell:
        assert summary["params_used"]["hog_orientations"] == 9  # module config default
        assert summary["params_used"]["hog_pixels_per_cell"] == [16, 16]
        assert summary["feature_length"] == summary["expected_length"]


def test_module_feature_config_is_forwarded(tmp_path):
    """The Phase 4 defect: full-module per-cell extraction used library
    defaults regardless of config. The config must now reach the extractor."""
    cfg = _module_config(tmp_path)
    cfg["params"]["features"].update({"hog_pixels_per_cell": [24, 24], "lbp_p": 6})
    mod = synthetic_module(rows=2, cols=3, seed=19)
    rep = ImagingPipeline(cfg).run(validate_arr(mod))
    for summary in rep.features["per_cell"]:
        assert summary["params_used"]["hog_pixels_per_cell"] == [24, 24]
        assert summary["params_used"]["lbp_p"] == 6
    # and the produced length matches the deterministic expectation for 24x24
    assert all(s["feature_length"] == s["expected_length"] for s in rep.features["per_cell"])


def test_feature_dimension_deterministic_for_shape_and_config(tmp_path):
    cell = synthetic_cell(300, seed=20)
    overrides = {"hog_pixels_per_cell": [12, 12], "lbp_p": 8}
    cfg = _cell_config(tmp_path, feature_overrides=overrides)
    pipe = ImagingPipeline(cfg)
    f1 = pipe.run(validate_arr(cell)).features
    f2 = ImagingPipeline(cfg).run(validate_arr(cell)).features
    assert f1["total_length"] == f2["total_length"]
    assert f1["vector_mean"] == f2["vector_mean"]
    assert f1["vector_l2"] == f2["vector_l2"]


def test_incompatible_feature_config_is_classified_not_fatal(tmp_path):
    """pixels_per_cell larger than the image: E401_FEATURES, recoverable —
    the pipeline continues and the report lists the invalidated output."""
    cell = synthetic_cell(60, seed=21)  # 60x60 cell
    cfg = _cell_config(tmp_path, feature_overrides={"hog_pixels_per_cell": [128, 128]})
    rep = ImagingPipeline(cfg).run(validate_arr(cell))
    assert rep.status == "partial"
    assert "features" in rep.partial_results["invalidated_outputs"]
    codes = [e["code"] for e in rep.error_summary]
    assert E401_FEATURES in codes
    stage = rep.stage("features")
    assert stage.status == "error" and stage.error_code == E401_FEATURES
    # earlier stages unaffected
    assert rep.quality["status"] in ("PASS", "WARN")


def test_unknown_enhancement_op_rejected_at_construction(tmp_path):
    cfg = _cell_config(tmp_path, enhance_ops=["solarize_v9"])
    with pytest.raises(KeyError, match="unknown enhancement op"):
        ImagingPipeline(cfg)
    assert "solarize_v9" not in OPS  # registry untouched


def test_quality_always_reads_pre_enhancement_image(tmp_path):
    """Even with enhancement enabled, quality metrics reflect the canonical
    capture — an enhancement op can never hide an acquisition problem."""
    cell = synthetic_cell(300, seed=22).astype(np.float64)
    noisy = np.clip(cell + np.random.default_rng(0).normal(0, 12, cell.shape),
                    0, 255).astype(np.uint8)
    cfg = _cell_config(tmp_path, enhance_ops=[{"op": "median_blur", "params": {"ksize": 5}}])
    rep = ImagingPipeline(cfg).run(validate_arr(noisy))
    # noisy image: SNR metric must be computed on the NOISY canonical image
    direct = ImagingPipeline(_cell_config(tmp_path)).run(validate_arr(noisy))
    assert rep.quality["metrics"]["snr_proxy"] == \
        pytest.approx(direct.quality["metrics"]["snr_proxy"], abs=1e-9)



def test_module_enhancement_ops_cannot_be_silently_ignored(tmp_path):
    cfg = _module_config(tmp_path, enhance_ops=[
        {"op": "clahe", "params": {"clip_limit": 2.0}}
    ])
    cfg["pipeline"]["stages"] = [
        stage for stage in cfg["pipeline"]["stages"] if stage != "enhance"
    ]
    with pytest.raises(ValueError, match="pipeline.stages omits 'enhance'"):
        ImagingPipeline(cfg)


def test_partial_cell_feature_failures_downgrade_report(tmp_path, monkeypatch):
    from wameed.imaging import pipeline as pipeline_module

    cfg = _module_config(tmp_path)
    original_validate = pipeline_module.validate_feature_compatibility
    calls = 0

    def fail_first_cell(params, image_shape):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise pipeline_module.FeatureConfigError("synthetic per-cell failure")
        return original_validate(params, image_shape)

    monkeypatch.setattr(
        pipeline_module, "validate_feature_compatibility", fail_first_cell
    )
    module = synthetic_module(rows=2, cols=3, seed=31)
    report = ImagingPipeline(cfg).run(validate_arr(module, "partial-cell-features"))

    assert report.status == "partial"
    partial = report.partial_results["partially_available_outputs"]["cell_features"]
    assert len(partial["failed_cells"]) == 1
    assert len(partial["available_cell_ids"]) == 5
    assert partial["expected_cell_count"] == 6



def test_full_module_default_stages_include_enhancement(tmp_path):
    config_path = tmp_path / "full_module.yaml"
    config_path.write_text(
        "pipeline:\n  mode: full_module\nparams: {}\n",
        encoding="utf-8",
    )
    cfg = load_pipeline_config(config_path)
    assert cfg["pipeline"]["stages"] == [
        "validate", "quality", "enhance", "rectify",
        "grid", "structures", "cell_features",
    ]
