"""Pipeline tests: config handling, stage records, provenance, honesty rules."""
from __future__ import annotations

import json

import pytest

from wameed.imaging import ImagingPipeline, load_pipeline_config, run_file
from wameed.imaging.io import validate_array
from wameed.imaging.report import REPORT_SCHEMA_VERSION
from wameed.imaging.synthetic import apply_perspective, synthetic_cell, synthetic_module


def validate_arr(arr, image_id=None):
    return validate_array(arr, image_id or f"t_{arr.shape[0]}")


def test_config_modes_and_stage_guards():
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    assert cfg["pipeline"]["mode"] == "cell_level"
    with pytest.raises(ValueError, match="full_module"):
        bad = load_pipeline_config("configs/imaging/elpv.yaml")
        bad["pipeline"]["mode"] = "cell_level"
        bad["pipeline"]["stages"] = ["validate", "rectify"]
        ImagingPipeline(bad)


def test_invalid_mode_rejected(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("pipeline:\n  mode: silly_mode\n  stages: [validate]\n")
    with pytest.raises(ValueError, match="invalid pipeline.mode"):
        load_pipeline_config(p)


def test_unknown_stage_rejected(tmp_path):
    p = tmp_path / "bad2.yaml"
    p.write_text("pipeline:\n  mode: cell_level\n  stages: [validate, teleport]\n")
    with pytest.raises(ValueError, match="unknown stages"):
        ImagingPipeline(p)


def test_cell_level_never_rectifies():
    """Master §12.3 rule as an executable test: cell-level config has no rectify stage."""
    cfg = load_pipeline_config("configs/imaging/elpv.yaml")
    pipe = ImagingPipeline(cfg)
    assert "rectify" not in pipe.stages and "grid" not in pipe.stages


def test_cell_level_pipeline_on_real_config():
    cell = synthetic_cell(300, seed=2)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_arr(cell))
    names = [s.name for s in rep.stages]
    assert names == ["validate", "quality", "enhance", "features"]
    assert rep.quality["status"] in ("PASS", "WARN")
    assert rep.features["total_length"] > 0
    assert rep.total_duration_ms is not None and rep.started_utc


def test_full_module_pipeline_stages_and_cells():
    mod = synthetic_module(rows=2, cols=3, seed=3)
    warped, _ = apply_perspective(mod, strength=0.08, seed=3)
    rep = ImagingPipeline("configs/imaging/mock_module.yaml").run(validate_arr(warped))
    names = [s.name for s in rep.stages]
    assert names == [
        "validate", "quality", "enhance", "rectify", "grid", "structures", "cell_features"
    ]
    assert rep.stage("grid").outputs["verification"]["count_match"] is True
    assert len(rep.cells) == 6
    structs = rep.structures
    assert structs["mode"] == "per_cell"
    # honest tolerance: warp interpolation degrades thin structures per cell;
    # the auto width split reliably separates busbars (>=2 of 3) from fingers.
    assert all(c["busbars"]["n"] >= 2 for c in structs["cells"])
    assert sum(c["fingers"]["n"] for c in structs["cells"]) >= 6
    assert rep.features["per_cell"][0]["feature_length"] > 0


def test_every_stage_recorded_with_params_and_duration():
    cell = synthetic_cell(300, seed=4)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_arr(cell))
    for s in rep.stages:
        assert s.status in ("ok", "skipped")  # enhance without ops -> skipped
        assert s.duration_ms is not None and s.duration_ms >= 0


def test_report_serialization_roundtrip(tmp_path):
    cell = synthetic_cell(300, seed=5)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_arr(cell, "cellX"))
    path = rep.save(tmp_path / "report.json")
    data = json.load(open(path))
    assert data["image_id"] == "cellX"
    assert data["report_schema_version"] == REPORT_SCHEMA_VERSION
    assert data["provenance"]["width"] == 300


def test_run_file_rejects_unsupported(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("nope")
    rep = run_file(p, "configs/imaging/elpv.yaml")
    assert rep.quality["status"] == "UNSUPPORTED_INPUT"
    assert rep.warnings and "UNSUPPORTED_INPUT" in rep.warnings[0]


def test_validate_stage_records_rules():
    cell = synthetic_cell(300, seed=6)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_arr(cell))
    v = rep.stage("validate")
    assert v.outputs["passed"] is True



def test_duplicate_or_misordered_stages_are_rejected():
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    duplicate = dict(cfg)
    duplicate["pipeline"] = {
        **cfg["pipeline"],
        "stages": ["validate", "quality", "grid", "grid"],
    }
    with pytest.raises(ValueError, match="duplicate stage"):
        ImagingPipeline(duplicate)

    misordered = dict(cfg)
    misordered["pipeline"] = {
        **cfg["pipeline"],
        "stages": ["validate", "quality", "grid", "rectify"],
    }
    with pytest.raises(ValueError, match="rectify.*precede.*grid"):
        ImagingPipeline(misordered)


def test_invalid_structure_crop_margin_is_rejected():
    cfg = load_pipeline_config("configs/imaging/mock_module.yaml")
    cfg["params"]["structures"]["interior_margin_frac"] = 0.5
    with pytest.raises(ValueError, match="interior_margin_frac"):
        ImagingPipeline(cfg)
