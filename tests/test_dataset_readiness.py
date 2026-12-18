from __future__ import annotations

from wameed.data.readiness import check_dataset_readiness


def test_preflight_reports_missing_core_datasets_without_downloading(tmp_path):
    report = check_dataset_readiness(tmp_path)
    assert report["status"] == "BLOCKED"
    assert report["ready_for_training"] is False
    ids = {item["dataset_id"] for item in report["datasets"]}
    assert {"elpv", "msps", "supsi"} <= ids
    assert len(report["blockers"]) == 3
    assert report["policy"]["downloads_performed"] is False


def test_optional_camera_evidence_does_not_block_core_readiness(tmp_path):
    report = check_dataset_readiness(tmp_path)
    camera = next(item for item in report["datasets"] if item["dataset_id"] == "camera_reference")
    assert camera["status"] == "NOT_CONFIGURED"
    assert camera["required"] is False


def test_preflight_blocks_supplied_but_invalid_optional_phase6_and_phase10_inputs(tmp_path):
    import json

    from wameed.data.readiness import check_dataset_readiness

    raw_root = tmp_path / "data" / "raw"
    raw_root.mkdir(parents=True)
    detection = tmp_path / "data" / "annotations" / "detection"
    (detection / "train").mkdir(parents=True)
    (detection / "test").mkdir(parents=True)
    (detection / "train" / "instances.json").write_text(
        json.dumps({"categories": "not-a-list"}), encoding="utf-8"
    )
    (detection / "test" / "instances.json").write_text(
        json.dumps({"categories": []}), encoding="utf-8"
    )
    electrical = tmp_path / "data" / "annotations" / "electrical"
    electrical.mkdir(parents=True)
    (electrical / "power_loss_calibration.json").write_text(
        json.dumps({"schema_version": "wrong", "samples": []}), encoding="utf-8"
    )
    (electrical / "measurement_pairs.json").write_text(
        json.dumps({"schema_version": "wrong", "pairs": []}), encoding="utf-8"
    )

    topology = tmp_path / "data" / "annotations" / "topology"
    topology.mkdir(parents=True)
    (topology / "manifest.json").write_text(
        json.dumps({"schema_version": "wrong", "samples": []}), encoding="utf-8"
    )

    phase8 = tmp_path / "data" / "local" / "phase8"
    phase8.mkdir(parents=True)
    (phase8 / "calibration_control_points.json").write_text(
        json.dumps({"pixel_points": []}), encoding="utf-8"
    )

    report = check_dataset_readiness(raw_root)
    blocker_ids = {item["dataset_id"] for item in report["blockers"]}
    assert "phase6_multiclass_annotations" in blocker_ids
    assert "phase10_power_loss_calibration" in blocker_ids
    assert "electrical_measurement_pairs" in blocker_ids
    assert "topology_annotations" in blocker_ids
    assert "phase8_planar_calibration" in blocker_ids


def test_preflight_blocks_partial_optional_annotations_and_orphan_cell_grid(tmp_path):
    import json

    raw_root = tmp_path / "data" / "raw"
    raw_root.mkdir(parents=True)
    detection = tmp_path / "data" / "annotations" / "detection"
    (detection / "train").mkdir(parents=True)
    (detection / "train" / "instances.json").write_text(
        json.dumps({"categories": []}), encoding="utf-8"
    )

    phase8 = tmp_path / "data" / "local" / "phase8"
    phase8.mkdir(parents=True)
    (phase8 / "cell_grid.json").write_text(
        json.dumps({
            "origin_x_mm": 0, "origin_y_mm": 0, "columns": 1, "rows": 1,
            "cell_width_mm": 100, "cell_height_mm": 100, "module_id": "M1",
        }),
        encoding="utf-8",
    )

    report = check_dataset_readiness(raw_root)
    blockers = {item["dataset_id"] for item in report["blockers"]}
    datasets = {item["dataset_id"]: item for item in report["datasets"]}
    assert "phase6_multiclass_annotations" in blockers
    assert datasets["phase6_multiclass_annotations"]["status"] == "INVALID"
    assert "phase8_planar_calibration" in blockers
    assert datasets["phase8_planar_calibration"]["status"] == "INVALID"


def test_preflight_blocks_partial_camera_and_topology_evidence(tmp_path):
    import json

    raw_root = tmp_path / "data" / "raw"
    raw_root.mkdir(parents=True)
    camera = tmp_path / "data" / "local" / "phase4.3" / "camera-a"
    camera.mkdir(parents=True)
    (camera / "quality_reference_manifest.json").write_text(
        json.dumps({"schema_version": "not-used-here"}), encoding="utf-8"
    )
    topology = tmp_path / "data" / "annotations" / "topology" / "samples"
    topology.mkdir(parents=True)

    report = check_dataset_readiness(raw_root)
    blockers = {item["dataset_id"] for item in report["blockers"]}
    datasets = {item["dataset_id"]: item for item in report["datasets"]}
    assert "camera_reference" in blockers
    assert datasets["camera_reference"]["status"] == "INVALID"
    assert "topology_annotations" in blockers
    assert datasets["topology_annotations"]["status"] == "INVALID"
