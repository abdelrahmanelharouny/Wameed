from __future__ import annotations

import hashlib
import json

import cv2
import numpy as np
import pytest
import yaml
from PIL import Image

from wameed.imaging.calibration import (
    CalibrationError,
    calibrate_quality_thresholds,
    load_calibration_profile,
    load_reference_capture_manifest,
    write_calibration_profile,
)
from wameed.imaging.pipeline import ImagingPipeline, load_pipeline_config
from wameed.imaging.quality import DEFAULT_THRESHOLDS
from wameed.imaging.synthetic import synthetic_cell


def _capture(kind: str, seed: int) -> np.ndarray:
    image = synthetic_cell(128, n_busbars=2, n_fingers=7, seed=seed).copy()
    rng = np.random.default_rng(seed + 10000)
    image = np.clip(image.astype(np.float32) + rng.normal(0, 1.5, image.shape), 0, 255).astype(np.uint8)
    if kind == "saturated":
        image[45:80, 45:80] = 255
    elif kind == "underexposed":
        image[:95, :] = 0
    elif kind == "blurred":
        image = cv2.GaussianBlur(image, (21, 21), 0)
    elif kind == "soft_focus":
        image = cv2.GaussianBlur(image, (7, 7), 0)
    elif kind == "ambient":
        image[:8, :] = 230
        image[-8:, :] = 230
        image[:, :8] = 230
        image[:, -8:] = 230
    elif kind != "clean":
        raise AssertionError(kind)
    return image


def _write_reference_set(tmp_path):
    captures = tmp_path / "captures"
    captures.mkdir()
    samples = []
    index = 0
    scenarios = [
        ("saturated", ["saturated"], "RETAKE"),
        ("underexposed", ["underexposed"], "RETAKE"),
        ("blurred", ["blurred"], "RETAKE"),
        ("soft_focus", ["soft_focus"], "WARN"),
        ("ambient", ["ambient_contamination"], "WARN"),
        ("clean", [], "PASS"),
    ]
    for split, count in (("calibration", 6), ("validation", 4)):
        for kind, tags, verdict in scenarios:
            for item in range(count):
                sample_id = f"{split}-{kind}-{item}"
                path = captures / f"{sample_id}.png"
                Image.fromarray(_capture(kind, 200 + index)).save(path)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                samples.append({
                    "sample_id": sample_id,
                    "image_path": f"captures/{path.name}",
                    "sha256": digest,
                    "capture_group_id": f"{split}-group-{item % 3}",
                    "split": split,
                    "issue_tags": tags,
                    "expected_verdict": verdict,
                    "adjudication": {
                        "status": "adjudicated",
                        "reviewer_id": "reviewer-test-01",
                        "reviewed_at": "2026-12-18T10:00:00Z",
                    },
                })
                index += 1
    manifest = {
        "schema_version": "wameed.quality-reference-captures.v1",
        "evidence_class": "synthetic_test_fixture",
        "test_only": True,
        "reference_set_id": "test-reference-set",
        "capture_protocol_version": "test-protocol-1",
        "camera_profile": {
            "profile_id": "camera-test-v1",
            "camera_model": "reference-test-camera",
            "sensor_bit_depth": 8,
            "pixel_format": "MONO8",
            "exposure_us": 500000,
            "gain_db": 0.0,
            "black_level": 0,
            "white_level": 255,
            "lens_model": "reference-test-lens",
            "working_distance_mm": 500,
            "capture_mode": "dark-field",
        },
        "samples": samples,
    }
    manifest_path = tmp_path / "reference_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def test_reference_manifest_checks_hashes_and_group_isolation(tmp_path):
    manifest = _write_reference_set(tmp_path)
    loaded = load_reference_capture_manifest(manifest)
    assert loaded["manifest"]["reference_set_id"] == "test-reference-set"
    assert len(loaded["samples"]) == 60

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["samples"][0]["capture_group_id"] = "shared-group"
    payload["samples"][36]["capture_group_id"] = "shared-group"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CalibrationError, match="capture-group leakage"):
        load_reference_capture_manifest(manifest)


def test_reference_manifest_rejects_path_escape(tmp_path):
    manifest = _write_reference_set(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["samples"][0]["image_path"] = "../outside.png"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CalibrationError, match="escapes"):
        load_reference_capture_manifest(manifest, verify_hashes=False)


def test_calibration_separates_fit_and_holdout_and_blocks_synthetic_acceptance(tmp_path):
    manifest = _write_reference_set(tmp_path)
    profile = calibrate_quality_thresholds(
        manifest,
        target_sensitivity=0.90,
        min_class_samples=5,
        min_validation_class_samples=3,
        min_verdict_accuracy=0.80,
    )
    assert profile["accepted"] is False
    assert any("synthetic test fixtures" in reason for reason in profile["acceptance_reasons"])
    assert profile["fit"]["partition"] == "calibration"
    assert profile["validation"]["partition"] == "validation"
    assert profile["validation"]["verdict_accuracy"] >= 0.80
    assert profile["thresholds"]["blur_warn_score"] > profile["thresholds"]["blur_min_score"]
    output = write_calibration_profile(profile, tmp_path / "synthetic-profile.json")
    with pytest.raises(CalibrationError, match="synthetic or non-camera evidence"):
        load_calibration_profile(output)


def test_rejected_profile_cannot_be_loaded(tmp_path):
    profile = {
        "schema_version": "wameed.quality-calibration.v1",
        "status": "rejected",
        "accepted": False,
        "evidence_class": "real_camera_reference",
        "camera_profile_id": "camera-profile-01",
        "manifest_sha256": "a" * 64,
        "threshold_source": "test",
        "thresholds": dict(DEFAULT_THRESHOLDS),
    }
    output = write_calibration_profile(profile, tmp_path / "rejected.json")
    with pytest.raises(CalibrationError, match="has not passed"):
        load_calibration_profile(output)


def test_pipeline_loads_accepted_profile_relative_to_config(tmp_path):
    profile = {
        "schema_version": "wameed.quality-calibration.v1",
        "status": "accepted",
        "accepted": True,
        "evidence_class": "real_camera_reference",
        "camera_profile_id": "camera-profile-01",
        "manifest_sha256": "a" * 64,
        "threshold_source": "camera_calibration:camera-profile-01:manifest_sha256:aaaaaaaaaaaaaaaa",
        "thresholds": dict(DEFAULT_THRESHOLDS),
    }
    profile["thresholds"]["saturation_max_ratio"] = 0.0125
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "camera.json").write_text(json.dumps(profile), encoding="utf-8")
    config = {
        "pipeline": {"mode": "cell_level"},
        "params": {"quality": {
            "calibration_profile": "profiles/camera.json",
            "camera_profile_id": "camera-profile-01",
        }},
    }
    config_path = tmp_path / "camera_pipeline.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    loaded = load_pipeline_config(config_path)
    assert loaded["params"]["quality"]["saturation_max_ratio"] == 0.0125
    assert loaded["params"]["quality"]["threshold_source"] == profile["threshold_source"]
    assert "calibration_profile" not in loaded["params"]["quality"]


def test_calibration_requires_class_labels_across_three_capture_groups(tmp_path):
    manifest = _write_reference_set(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    for sample in payload["samples"]:
        if sample["split"] == "calibration" and "saturated" in sample["issue_tags"]:
            sample["capture_group_id"] = "single-positive-group"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CalibrationError, match="at least three capture groups"):
        load_reference_capture_manifest(manifest)


def test_reference_manifest_rejects_non_object_json_root(tmp_path):
    manifest = tmp_path / "invalid-root.json"
    manifest.write_text("[]", encoding="utf-8")
    with pytest.raises(CalibrationError, match="root must be a JSON object"):
        load_reference_capture_manifest(manifest)


def test_profile_loader_rejects_out_of_range_thresholds(tmp_path):
    profile = {
        "schema_version": "wameed.quality-calibration.v1",
        "status": "accepted",
        "accepted": True,
        "evidence_class": "real_camera_reference",
        "camera_profile_id": "camera-profile-01",
        "manifest_sha256": "a" * 64,
        "threshold_source": "camera_calibration:camera-profile-01",
        "thresholds": dict(DEFAULT_THRESHOLDS),
    }
    profile["thresholds"]["saturation_max_ratio"] = 1.5
    output = write_calibration_profile(profile, tmp_path / "invalid-range.json")
    with pytest.raises(CalibrationError, match="saturation_max_ratio"):
        load_calibration_profile(output)


def test_pipeline_dict_cannot_bypass_calibration_profile_validation():
    config = {
        "pipeline": {"mode": "cell_level", "stages": ["validate", "quality"]},
        "params": {"quality": {"calibration_profile": "unvalidated.json"}},
    }
    with pytest.raises(ValueError, match="must be loaded from a YAML path"):
        ImagingPipeline(config)


def test_pipeline_profile_requires_explicit_camera_profile_id(tmp_path):
    profile = {
        "schema_version": "wameed.quality-calibration.v1",
        "status": "accepted",
        "accepted": True,
        "evidence_class": "real_camera_reference",
        "camera_profile_id": "camera-profile-01",
        "manifest_sha256": "a" * 64,
        "threshold_source": "camera_calibration:camera-profile-01",
        "thresholds": dict(DEFAULT_THRESHOLDS),
    }
    profile_path = tmp_path / "camera.json"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    config = {
        "pipeline": {"mode": "cell_level"},
        "params": {"quality": {"calibration_profile": str(profile_path)}},
    }
    config_path = tmp_path / "pipeline.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ValueError, match="camera_profile_id is required"):
        load_pipeline_config(config_path)
