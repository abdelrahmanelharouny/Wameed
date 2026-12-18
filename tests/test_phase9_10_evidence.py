from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
from PIL import Image

from wameed.electrical.evidence import (
    EvidenceManifestError,
    compare_electrical_manifest,
    evaluate_topology_manifest,
)
from wameed.electrical.power import ElectricalMeasurement, compare_measured_power


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_topology_manifest_requires_review_and_verifies_files(tmp_path):
    fingers = np.zeros((8, 10), dtype=np.uint8)
    busbars = np.zeros_like(fingers)
    busbars[:, 2] = 255
    fingers[4, 2:8] = 255
    Image.fromarray(fingers).save(tmp_path / "fingers.png")
    Image.fromarray(busbars).save(tmp_path / "busbars.png")
    manifest = {
        "schema_version": "wameed.topology-annotations.v1",
        "samples": [{
            "sample_id": "cell-001",
            "annotation_status": "REVIEWED",
            "reviewer_id": "reviewer-1",
            "finger_mask": "fingers.png",
            "finger_mask_sha256": _sha(tmp_path / "fingers.png"),
            "busbar_mask": "busbars.png",
            "busbar_mask_sha256": _sha(tmp_path / "busbars.png"),
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    report = evaluate_topology_manifest(path, tmp_path / "report.json")
    assert report["sample_count"] == 1
    assert report["electrical_state"] == "NOT_MEASURED"
    assert report["c06_asserted"] is False


def test_topology_manifest_rejects_path_traversal(tmp_path):
    outside = tmp_path.parent / "outside.png"
    Image.fromarray(np.zeros((3, 3), dtype=np.uint8)).save(outside)
    manifest = {
        "schema_version": "wameed.topology-annotations.v1",
        "samples": [{
            "sample_id": "unsafe",
            "annotation_status": "REVIEWED",
            "reviewer_id": "reviewer-1",
            "finger_mask": "../outside.png",
            "finger_mask_sha256": _sha(outside),
            "busbar_mask": "../outside.png",
            "busbar_mask_sha256": _sha(outside),
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EvidenceManifestError, match="escapes"):
        evaluate_topology_manifest(path, tmp_path / "report.json")


def test_electrical_pair_manifest_runs_matched_comparison(tmp_path):
    common = {
        "specimen_id": "cell-01",
        "condition_id": "state-A",
        "protocol_id": "iv-v1",
        "instrument_calibration_id": "cal-2026-01",
        "timestamp_utc": "2026-12-18T10:00:00Z",
        "voltage_uncertainty_v": 0.01,
        "current_uncertainty_a": 0.01,
    }
    manifest = {
        "schema_version": "wameed.electrical-measurement-pairs.v1",
        "pairs": [{
            "pair_id": "pair-1",
            "reference": {
                **common, "measurement_id": "ref", "voltage_v": 10.0, "current_a": 2.0
            },
            "observed": {
                **common, "measurement_id": "obs", "voltage_v": 9.0, "current_a": 1.8
            },
        }],
    }
    path = tmp_path / "pairs.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    report = compare_electrical_manifest(path, tmp_path / "out.json")
    assert report["pair_count"] == 1
    assert report["results"][0]["comparison"]["reference_minus_observed_output_power_w"] == pytest.approx(3.8)


def test_measured_power_rejects_self_comparison():
    measurement = ElectricalMeasurement(
        measurement_id="same-reading",
        specimen_id="cell-1",
        condition_id="STC",
        protocol_id="protocol-v1",
        instrument_calibration_id="meter-cal-1",
        timestamp_utc="2026-12-18T10:00:00Z",
        voltage_v=10.0,
        current_a=2.0,
        voltage_uncertainty_v=0.01,
        current_uncertainty_a=0.01,
    )
    with pytest.raises(ValueError, match="distinct measurement_id"):
        compare_measured_power(measurement, measurement)
