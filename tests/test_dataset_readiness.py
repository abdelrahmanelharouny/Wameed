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
