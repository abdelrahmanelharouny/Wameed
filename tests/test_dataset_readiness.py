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
