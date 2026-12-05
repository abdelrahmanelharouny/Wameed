"""Phase 4.1 report schema & serialization reliability tests (Workstream 5.3/5.4, P41-014/015).

Reports must remain valid JSON under hostile payloads (numpy types, NaN/inf,
matrices, nested metadata), must represent partial/complete processing
honestly, and must stay backward-compatible (additive-only schema).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from wameed.imaging import ImagingPipeline, load_pipeline_config
from wameed.imaging.errors import PipelineFailure
from wameed.imaging.io import validate_array
from wameed.imaging.report import (
    REPORT_SCHEMA_VERSION,
    ProcessingReport,
    StageRecord,
    sanitize_json,
)
from wameed.imaging.synthetic import synthetic_cell, synthetic_module

LEGACY_KEYS = ("report_schema_version", "image_id", "provenance", "quality",
               "stages", "warnings", "cells", "structures", "features",
               "config_snapshot", "total_duration_ms", "started_utc")


# ------------------------------------------------------- P41-014 status model
def test_complete_run_reports_complete():
    cell = synthetic_cell(300, seed=81)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_array(cell, "cell81"))
    assert rep.status == "complete"
    assert rep.needs_review is False
    assert rep.partial_results["invalidated_outputs"] == []
    data = rep.to_dict()
    assert data["status"] == "complete"
    assert data["completion_state"].startswith("complete")


def test_partial_run_represented_honestly():
    mod = np.full((600, 900), 170, dtype=np.uint8)
    rep = ImagingPipeline("configs/imaging/mock_module.yaml").run(validate_array(mod, "mod83"))
    assert rep.status == "partial"
    data = rep.to_dict()
    assert data["status"] == "partial"
    assert data["partial_results"]["invalidated_outputs"]
    codes = [e["code"] for e in data["error_summary"]]
    assert "E302_GRID" in codes          # grid failure recorded
    assert "E101_QUALITY_GATE" in codes  # the flat image also fails the quality gate
    assert data["needs_review"] is True
    assert data["completion_state"].startswith("partial")


def test_record_failure_unit_contract():
    rep = ProcessingReport(image_id="unit")
    fail = PipelineFailure("E201_ENHANCEMENT", "op exploded", stage="enhance")
    rec = rep.add_stage(StageRecord(name="enhance", status="error"))
    rep.record_failure(fail)
    assert rep.status == "partial"
    assert rep.error_summary[0]["code"] == "E201_ENHANCEMENT"
    assert rec.error_code == "E201_ENHANCEMENT"
    assert rec.error_severity == "recoverable"
    assert "enhance" in rep.partial_results["invalidated_outputs"]
    # merging repeated failures does not duplicate entries
    rep.record_failure(PipelineFailure("E201_ENHANCEMENT", "op exploded again", stage="enhance"))
    assert rep.partial_results["invalidated_outputs"].count("enhance") == 1
    with pytest.raises(ValueError):
        PipelineFailure("E777_NO_SUCH_CODE", "bogus")  # unregistered codes refused


# --------------------------------------------------- P41-015 serialization
def test_sanitize_numpy_and_nonfinite():
    notes: list[str] = []
    payload = {
        "arr": np.array([[1, 2], [3, 4]], dtype=np.uint16),
        "scalar_i": np.int64(7),
        "scalar_f": np.float64(0.25),
        "bad": float("nan"),
        "inf": float("inf"),
        "tup": (1, 2),
        "s": {"b", "a"},
        "nested": {"m": np.eye(3)},
    }
    safe = sanitize_json(payload, notes)
    assert safe["arr"] == [[1, 2], [3, 4]]
    assert safe["scalar_i"] == 7 and isinstance(safe["scalar_i"], int)
    assert safe["scalar_f"] == 0.25
    assert safe["bad"] is None and safe["inf"] is None
    assert safe["tup"] == [1, 2]
    assert safe["s"] == ["a", "b"]
    json.dumps(safe, allow_nan=False)  # strict JSON holds
    assert any("nan" in n for n in notes)
    assert any("inf" in n.replace("Infinity", "inf") or "$.inf" in n for n in notes)


def test_report_save_survives_nan_in_stage_outputs(tmp_path):
    rep = ProcessingReport(image_id="hostile")
    rec = rep.add_stage(StageRecord(name="quality", status="ok"))
    rec.outputs = {"metric": float("nan"), "huge": float("inf"), "ok": 1}
    path = rep.save(tmp_path / "hostile.json")
    loaded = json.loads(Path(path).read_text())
    assert loaded["stages"][0]["outputs"]["metric"] is None
    assert loaded["stages"][0]["outputs"]["huge"] is None
    assert loaded["stages"][0]["outputs"]["ok"] == 1
    assert rep.serialization_notes  # the substitution was recorded, not silent
    assert loaded["serialization_notes"]


def test_report_save_survives_numpy_types(tmp_path):
    rep = ProcessingReport(image_id="numpy")
    rec = rep.add_stage(StageRecord(name="grid", status="ok"))
    rec.outputs = {"rows": np.int32(2), "ratio": np.float32(0.5),
                   "matrix": np.eye(3), "flags": np.array([True, False])}
    path = rep.save(tmp_path / "numpy.json")
    loaded = json.loads(Path(path).read_text())
    out = loaded["stages"][0]["outputs"]
    assert out["rows"] == 2 and out["ratio"] == pytest.approx(0.5)
    assert out["matrix"] == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    assert out["flags"] == [True, False]


def test_write_json_strict_rejects_nan_and_cleans_tmp(tmp_path):
    from wameed.common import write_json

    with pytest.raises(ValueError):
        write_json(tmp_path / "x.json", {"v": float("nan")}, allow_nan=False)
    assert not list(tmp_path.glob("*.tmp"))  # interrupted write leaves no tmp


def test_schema_is_backward_compatible_additive():
    cell = synthetic_cell(300, seed=82)
    rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_array(cell, "cell81"))
    data = rep.to_dict()
    for key in LEGACY_KEYS:
        assert key in data, f"legacy key removed: {key}"
    assert data["report_schema_version"] == REPORT_SCHEMA_VERSION
    # new keys present alongside legacy ones
    for key in ("status", "completion_state", "needs_review", "error_summary",
                "partial_results", "rectification"):
        assert key in data


def test_e2e_report_serialization_full_module(tmp_path):
    mod = synthetic_module(rows=2, cols=3, seed=83)
    rep = ImagingPipeline("configs/imaging/mock_module.yaml").run(validate_array(mod, "mod83"))
    path = rep.save(tmp_path / "module.json")
    data = json.loads(Path(path).read_text())
    assert data["status"] == "complete"
    assert data["rectification"]["homography"]["matrix_inverse"] is not None
    assert len(data["rectification"]["homography"]["matrix"]) == 3
    assert data["cells"] and data["cells"][0]["coordinate_mapping"]["status"] == "full_chain"
    assert data["structures"]["mode"] == "per_cell"
    # no non-finite tokens anywhere in the file
    text = Path(path).read_text()
    assert "NaN" not in text and "Infinity" not in text


def test_math_edge_values_roundtrip(tmp_path):
    rep = ProcessingReport(image_id="edges")
    rec = rep.add_stage(StageRecord(name="x", status="ok"))
    rec.outputs = {"tiny": 5e-324, "big": 1.7e308, "neg": -0.0, "py_inf": math.inf}
    path = rep.save(tmp_path / "edges.json")
    loaded = json.loads(Path(path).read_text())
    assert loaded["stages"][0]["outputs"]["tiny"] == 5e-324
    assert loaded["stages"][0]["outputs"]["big"] == 1.7e308
    assert loaded["stages"][0]["outputs"]["neg"] == 0
    assert loaded["stages"][0]["outputs"]["py_inf"] is None
