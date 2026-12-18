from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
from PIL import Image

from wameed.electrical.features import (
    PowerFeatureAssemblyError,
    assemble_phase10_power_loss_input,
)
from wameed.geometry.calibration import fit_planar_calibration, save_calibration


def _write_json(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    return path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixtures(tmp_path, specimen_count=20):
    rng = np.random.default_rng(20261219)
    calibration = fit_planar_calibration(
        [[0, 0], [12, 0], [12, 12], [0, 12]],
        [[0, 0], [12, 0], [12, 12], [0, 12]],
        check_pixel_points=[[2, 2], [10, 2], [10, 10], [2, 10]],
        check_physical_points_mm=[[2, 2], [10, 2], [10, 10], [2, 10]],
        image_shape_hw=[12, 12],
        source_image_sha256="a" * 64,
        reference_description="synthetic calibrated square for contract testing",
        max_rms_error_mm=0.01,
        max_check_error_mm=0.01,
    )
    calibration_path = tmp_path / "calibration.json"
    save_calibration(calibration, calibration_path)

    grid = {
        "origin_x_mm": 0.0, "origin_y_mm": 0.0,
        "columns": 1, "rows": 1,
        "cell_width_mm": 12.0, "cell_height_mm": 12.0,
        "gap_x_mm": 0.0, "gap_y_mm": 0.0,
        "module_id": "synthetic-module",
    }
    geometry_rows = []
    topology_rows = []
    review_rows = []
    pairs = []
    crack_dir = tmp_path / "crack_masks"
    crack_dir.mkdir()
    phase7_root = tmp_path / "phase7"
    predicted_mask_dir = phase7_root / "predicted_masks"
    predicted_mask_dir.mkdir(parents=True)

    for index in range(specimen_count):
        sample_id = f"sample-{index:02d}"
        specimen_id = f"specimen-{index:02d}"
        area = float(rng.integers(1, 25))
        crack_pixels = int(rng.integers(2, 11))
        interrupted = int(rng.integers(0, 10))
        disconnected = int(rng.integers(0, 10))
        busbar_breaks = int(rng.integers(0, 5))

        crack_mask = np.zeros((12, 12), dtype=np.uint8)
        crack_mask[2, 1:1 + crack_pixels] = 255
        crack_path = crack_dir / f"{sample_id}.png"
        Image.fromarray(crack_mask).save(crack_path)

        defect_mask = np.zeros((12, 12), dtype=np.uint8)
        defect_mask[0, :int(area)] = 255
        defect_path = predicted_mask_dir / f"{sample_id}.png"
        Image.fromarray(defect_mask).save(defect_path)

        review_rows.append({
            "sample_id": sample_id,
            "specimen_id": specimen_id,
            "cell_id": "R01C01",
            "review_status": "REVIEWED",
            "reviewer_id": "reviewer-feature-1",
            "geometry_review_status": "REVIEWED",
            "geometry_reviewer_id": "reviewer-geometry-1",
            "crack_mask_path": f"crack_masks/{sample_id}.png",
            "crack_mask_sha256": _sha(crack_path),
            "expected_finger_count": 100,
            "interrupted_finger_count": interrupted,
            "disconnected_finger_count": disconnected,
            "busbar_discontinuity_count": busbar_breaks,
        })

        geometry_rows.append({
            "sample_id": sample_id,
            "prediction_mask": f"predicted_masks/{sample_id}.png",
            "prediction_mask_sha256": _sha(defect_path),
            "metrics": {
                "physical_measurements_available": True,
                "calibration_id": calibration["calibration_id"],
                "defect_area_mm2_planar": area,
                "components": [{
                    "cell_assignment": {
                        "location_type": "cell",
                        "cell_id": "R01C01",
                    },
                    "bbox_corners_xy_mm": [
                        [1.0, 1.0], [2.0, 1.0], [2.0, 2.0], [1.0, 2.0]
                    ],
                }],
            },
        })
        topology_rows.append({
            "sample_id": sample_id,
            "reviewer_id": "reviewer-topology-1",
            "result": {
                "schema_version": "wameed.conductor-graph.v1",
                "electrical_state": "NOT_MEASURED",
                "c06_asserted": False,
                "observed_counts": {
                    "busbar_regions": 2,
                    "finger_segments_after_reviewed_exclusions": 100,
                    "interruption_pixels_excluded": interrupted,
                },
                "isolated_finger_segment_nodes": [f"F{index:04d}"] if disconnected else [],
                "visible_unconnected_busbar_pairs": [["B001", "B002"]] if busbar_breaks else [],
                "connected_component_count": 2 if busbar_breaks else 1,
                "review_status": "REVIEW_REQUIRED",
            },
        })
        common = {
            "specimen_id": specimen_id,
            "condition_id": "STC-25C-1000W-M2",
            "protocol_id": "PROTO-EL-V1",
            "instrument_calibration_id": "METER-CAL-01",
            "timestamp_utc": "2026-12-18T10:00:00Z",
            "voltage_uncertainty_v": 0.01,
            "current_uncertainty_a": 0.01,
        }
        pairs.append({
            "pair_id": f"pair-{index:02d}",
            "sample_id": sample_id,
            "reference": {
                **common, "measurement_id": f"ref-{index:02d}",
                "voltage_v": 10.0, "current_a": 1.0,
            },
            "observed": {
                **common, "measurement_id": f"obs-{index:02d}",
                "voltage_v": 9.7, "current_a": 0.98,
            },
        })

    geometry_report = _write_json(tmp_path / "geometry.json", {
        "schema_version": "wameed.phase8-calibrated-mask-report.v1",
        "source_phase7_experiment": str(phase7_root),
        "calibration_id": calibration["calibration_id"],
        "calibration_record_sha256": calibration["record_sha256"],
        "cell_grid": grid,
        "results": geometry_rows,
    })
    topology_report = _write_json(tmp_path / "topology.json", {
        "schema_version": "wameed.topology-evidence-report.v1",
        "electrical_state": "NOT_MEASURED",
        "c06_asserted": False,
        "results": topology_rows,
    })
    review_manifest = _write_json(tmp_path / "phase10_feature_review.json", {
        "schema_version": "wameed.phase10-feature-review.v1",
        "calibration_id": calibration["calibration_id"],
        "samples": review_rows,
    })
    electrical_manifest = _write_json(tmp_path / "measurement_pairs.json", {
        "schema_version": "wameed.electrical-measurement-pairs.v1",
        "pairs": pairs,
    })
    return {
        "geometry": geometry_report,
        "topology": topology_report,
        "review": review_manifest,
        "electrical": electrical_manifest,
        "calibration": calibration_path,
    }


def _assemble(paths):
    return assemble_phase10_power_loss_input(
        geometry_report_path=paths["geometry"],
        topology_report_path=paths["topology"],
        feature_review_manifest_path=paths["review"],
        measurement_pairs_manifest_path=paths["electrical"],
        calibration_path=paths["calibration"],
    )


def test_phase8_9_and_electrical_evidence_assemble_into_phase10_features(tmp_path):
    paths = _fixtures(tmp_path)
    payload = _assemble(paths)

    assert payload["schema_version"] == "wameed.power-loss-calibration-input.v1"
    assert payload["assembly"]["feature_input_status"] == "READY_FOR_PHASE10_CALIBRATION"
    assert payload["assembly"]["model_fit_performed"] is False
    assert payload["assembly"]["independent_specimen_count"] == 20
    assert len(payload["samples"]) == 20
    sample = payload["samples"][0]
    assert set(sample["features"]) == {
        "defect_area_fraction",
        "crack_length_mm_per_cell_diagonal",
        "interrupted_finger_fraction",
        "disconnected_finger_fraction",
        "busbar_discontinuity_count",
    }
    geometry = json.loads(paths["geometry"].read_text(encoding="utf-8"))
    expected_area_fraction = (
        geometry["results"][0]["metrics"]["defect_area_mm2_planar"] / 144.0
    )
    assert sample["features"]["defect_area_fraction"] == pytest.approx(
        expected_area_fraction
    )
    review = json.loads(paths["review"].read_text(encoding="utf-8"))
    first_review = review["samples"][0]
    assert sample["features"]["interrupted_finger_fraction"] == pytest.approx(
        first_review["interrupted_finger_count"] / first_review["expected_finger_count"]
    )
    assert sample["features"]["disconnected_finger_fraction"] == pytest.approx(
        first_review["disconnected_finger_count"] / first_review["expected_finger_count"]
    )
    assert sample["evidence"]["topology"]["electrical_state"] == "NOT_MEASURED"
    assert sample["evidence"]["topology"]["c06_asserted"] is False
    assert len(payload["assembly"]["source_sha256"]) == 5


def test_phase10_assembly_rejects_sample_id_mismatch(tmp_path):
    paths = _fixtures(tmp_path)
    topology = json.loads(paths["topology"].read_text(encoding="utf-8"))
    topology["results"].pop()
    _write_json(paths["topology"], topology)

    with pytest.raises(PowerFeatureAssemblyError, match="Phase 9 topology is missing"):
        _assemble(paths)


def test_phase10_assembly_rejects_specimen_id_mismatch(tmp_path):
    paths = _fixtures(tmp_path)
    electrical = json.loads(paths["electrical"].read_text(encoding="utf-8"))
    electrical["pairs"][0]["reference"]["specimen_id"] = "wrong-specimen"
    electrical["pairs"][0]["observed"]["specimen_id"] = "wrong-specimen"
    _write_json(paths["electrical"], electrical)

    with pytest.raises(PowerFeatureAssemblyError, match="specimen_id mismatch"):
        _assemble(paths)


def test_phase10_assembly_rejects_stale_crack_mask_hash(tmp_path):
    paths = _fixtures(tmp_path)
    review = json.loads(paths["review"].read_text(encoding="utf-8"))
    review["samples"][0]["crack_mask_sha256"] = "0" * 64
    _write_json(paths["review"], review)

    with pytest.raises(PowerFeatureAssemblyError, match="SHA-256 mismatch"):
        _assemble(paths)


def test_phase10_assembly_rejects_calibration_mismatch(tmp_path):
    paths = _fixtures(tmp_path)
    review = json.loads(paths["review"].read_text(encoding="utf-8"))
    review["calibration_id"] = "wrong-calibration"
    _write_json(paths["review"], review)

    with pytest.raises(PowerFeatureAssemblyError, match="calibration_id does not match"):
        _assemble(paths)


def test_phase10_assembly_rejects_non_reviewed_topology_assertion(tmp_path):
    paths = _fixtures(tmp_path)
    topology = json.loads(paths["topology"].read_text(encoding="utf-8"))
    topology["results"][0]["result"]["electrical_state"] = "ELECTRICALLY_DISCONNECTED"
    _write_json(paths["topology"], topology)

    with pytest.raises(PowerFeatureAssemblyError, match="unsupported electrical assertion"):
        _assemble(paths)



def test_phase10_assembly_rejects_changed_phase8_defect_mask(tmp_path):
    paths = _fixtures(tmp_path)
    geometry = json.loads(paths["geometry"].read_text(encoding="utf-8"))
    geometry["results"][0]["prediction_mask_sha256"] = "0" * 64
    _write_json(paths["geometry"], geometry)

    with pytest.raises(PowerFeatureAssemblyError, match="Phase 8 defect mask.*SHA-256 mismatch"):
        _assemble(paths)


def test_phase10_assembly_rejects_unreviewed_phase8_geometry(tmp_path):
    paths = _fixtures(tmp_path)
    review = json.loads(paths["review"].read_text(encoding="utf-8"))
    review["samples"][0]["geometry_review_status"] = "PENDING"
    _write_json(paths["review"], review)

    with pytest.raises(PowerFeatureAssemblyError, match="geometry_review_status=REVIEWED"):
        _assemble(paths)



def test_phase10_assembly_rejects_component_crossing_reviewed_cell_boundary(tmp_path):
    paths = _fixtures(tmp_path)
    geometry = json.loads(paths["geometry"].read_text(encoding="utf-8"))
    geometry["results"][0]["metrics"]["components"][0]["bbox_corners_xy_mm"][2] = [
        12.5, 2.0
    ]
    _write_json(paths["geometry"], geometry)

    with pytest.raises(PowerFeatureAssemblyError, match="crosses the reviewed cell boundary"):
        _assemble(paths)
