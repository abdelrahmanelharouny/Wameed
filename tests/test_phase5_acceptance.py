"""Phase 5.1 evidence-package validator tests."""
from __future__ import annotations

import csv
import hashlib
import json

from wameed.classification.acceptance import validate_phase5_artifacts


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _make_model(root, model_name, artifact, n_test=4):
    model_dir = root / model_name
    model_dir.mkdir(parents=True)
    artifact.write_bytes(f"checkpoint-{model_name}".encode())
    class_names = ("0.00", "0.33", "0.67", "1.00")
    test = {
        "n_samples": n_test,
        "per_class": {name: {"support": 1, "f1-score": 1.0} for name in class_names},
        "accuracy": 1.0,
        "balanced_accuracy": 1.0,
        "macro_f1": 1.0,
        "ordinal_severity_mae": 0.0,
        "ordinal_severity_rmse": 0.0,
        "ece_15_bins": 0.0,
        "multiclass_brier_score": 0.0,
        "calibration": {"threshold_source": "validation confidence; min coverage target=0.8"},
    }
    _write_json(model_dir / "evaluation.json", {"test": test})
    _write_json(model_dir / "error_analysis.json", {"n_test_samples": n_test})
    (model_dir / "MODEL_CARD.md").write_text("Synthetic test card", encoding="utf-8")
    with (model_dir / "test_predictions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split"])
        for index in range(n_test):
            writer.writerow([f"test_{index}", "test"])
    return {
        "model": model_name,
        "artifact_path": str(artifact),
        "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "validation_macro_f1": 1.0,
    }


def test_complete_phase5_artifact_package_is_ready_for_review(tmp_path):
    artifact_root = tmp_path / "checkpoints"
    artifact_root.mkdir()
    root = tmp_path / "run"
    root.mkdir()
    models = [
        _make_model(root, "hog_svm", artifact_root / "hog.joblib"),
        _make_model(root, "resnet18", artifact_root / "resnet.pt"),
    ]
    split = tmp_path / "split_manifest.json"
    split.write_text('{"dataset_id":"elpv","split_sample_ids":{"train":[],"val":[],"test":["test_0","test_1","test_2","test_3"]}}', encoding="utf-8")
    split_sha = hashlib.sha256(split.read_bytes()).hexdigest()
    _write_json(root / "experiment_record.json", {
        "dataset": {
            "dataset_id": "elpv", "n_samples": 2624, "exact_image_hashes_verified": True,
            "split_validation_errors": [], "split_manifest_sha256": split_sha,
        },
        "evaluation": {
            "test_not_used_for_selection": True,
            "test_role": "single held-out evaluation after validation choices",
            "validation_role": "model selection, temperature calibration and threshold selection are fitted on validation only",
        },
        "models": models,
    })
    _write_json(root / "comparison.json", {
        "models": [{"model": "hog_svm"}, {"model": "resnet18"}],
        "test_metrics_are_not_used_for_model_selection": True,
        "preferred_model_by_validation_only": "hog_svm",
    })
    report = validate_phase5_artifacts(root, split_manifest=split)
    assert report["status"] == "READY_FOR_DOMAIN_REVIEW", report["errors"]
    assert report["scientific_acceptance"] == "PENDING_DOMAIN_OWNER_REVIEW"


def test_phase5_validator_blocks_missing_checkpoint_hash(tmp_path):
    root = tmp_path / "run"
    root.mkdir()
    _make_model(root, "hog_svm", tmp_path / "hog.joblib")
    report = validate_phase5_artifacts(root)
    assert report["status"] == "BLOCKED"

def test_phase5_validator_rejects_different_test_sample_sets(tmp_path):
    artifact_root = tmp_path / "checkpoints"
    artifact_root.mkdir()
    root = tmp_path / "run"
    root.mkdir()
    models = [
        _make_model(root, "hog_svm", artifact_root / "hog.joblib"),
        _make_model(root, "resnet18", artifact_root / "resnet.pt"),
    ]
    predictions = root / "resnet18" / "test_predictions.csv"
    with predictions.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split"])
        for index in range(4):
            writer.writerow([f"different_{index}", "test"])
    split = tmp_path / "split_manifest.json"
    split.write_text('{"dataset_id":"elpv","split_sample_ids":{"train":[],"val":[],"test":["test_0","test_1","test_2","test_3"]}}', encoding="utf-8")
    split_sha = hashlib.sha256(split.read_bytes()).hexdigest()
    _write_json(root / "experiment_record.json", {
        "dataset": {
            "dataset_id": "elpv", "n_samples": 2624, "exact_image_hashes_verified": True,
            "split_validation_errors": [], "split_manifest_sha256": split_sha,
        },
        "evaluation": {
            "test_not_used_for_selection": True,
            "test_role": "single held-out evaluation after validation choices",
            "validation_role": "model selection, temperature calibration and threshold selection",
        },
        "models": models,
    })
    _write_json(root / "comparison.json", {
        "models": [{"model": "hog_svm"}, {"model": "resnet18"}],
        "test_metrics_are_not_used_for_model_selection": True,
        "preferred_model_by_validation_only": "hog_svm",
    })
    report = validate_phase5_artifacts(root, split_manifest=split)
    assert report["status"] == "BLOCKED"
    assert any(item["check"] == "same_test_population" and not item["passed"] for item in report["checks"])
