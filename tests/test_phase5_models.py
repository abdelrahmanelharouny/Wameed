"""Synthetic, data-independent smoke tests for the selected Phase 5 models."""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("sklearn")

from wameed.classification.data import ELPVRecord
from wameed.classification.training import extract_hog_matrix, train_hog_svm


def _records(split: str, n_per_class: int = 5):
    records, targets, images = [], [], []
    rng = np.random.default_rng(17 + len(split))
    for label in range(4):
        for index in range(n_per_class):
            image = rng.normal(0.1 + label * 0.2, 0.04, size=(64, 64)).astype(np.float32)
            image[:, (label * 11 + 2):(label * 11 + 5)] += 0.35
            images.append(np.clip(image, 0, 1))
            targets.append(label)
            records.append(ELPVRecord(
                sample_id=f"{split}_{label}_{index}", image_path="synthetic-only.png",
                severity=(0.0, 1/3, 2/3, 1.0)[label], target=label,
                module_type="mono", split=split, group_id=f"{split}_{label}_{index}", sha256="synthetic",
            ))
    return np.asarray(images), np.asarray(targets, dtype=np.int64), records


def test_hog_descriptor_is_fixed_length_and_finite():
    images = np.random.default_rng(1).random((3, 64, 64), dtype=np.float32)
    matrix = extract_hog_matrix(images)
    assert matrix.shape[0] == 3 and matrix.shape[1] > 0
    assert np.isfinite(matrix).all()


def test_hog_svm_training_calibrates_on_validation_and_writes_artifacts(tmp_path):
    images, labels, records = {}, {}, {}
    for split in ("train", "val", "test"):
        images[split], labels[split], records[split] = _records(split, n_per_class=5)
    config = {"image_size": 64, "seed": 42, "batch_size": 4, "epochs": 1, "patience": 1}
    provenance = {"split_policy": "synthetic smoke split", "split_unit": "synthetic groups",
                  "split_manifest_sha256": "synthetic", "labels_csv_sha256": "synthetic"}
    result = train_hog_svm(images, labels, records, tmp_path, 42, 0.8, config, provenance)
    assert (tmp_path / "hog_svm/model.joblib").exists()
    assert (tmp_path / "hog_svm/evaluation.json").exists()
    assert (tmp_path / "hog_svm/MODEL_CARD.md").exists()
    assert result["test"]["n_samples"] == 20
    assert "calibration" in result["test"]


def test_resnet18_forward_and_training_smoke(tmp_path):
    torch = pytest.importorskip("torch")
    from wameed.classification.models import ResNet18
    from wameed.classification.training import train_resnet18
    torch.set_num_threads(1)
    model = ResNet18(num_classes=4, in_channels=1)
    assert model(torch.zeros(2, 1, 64, 64)).shape == (2, 4)
    rng = np.random.default_rng(91)
    images = {"train": rng.random((8, 64, 64), dtype=np.float32),
              "val": rng.random((4, 64, 64), dtype=np.float32),
              "test": rng.random((4, 64, 64), dtype=np.float32)}
    labels = {"train": np.tile(np.arange(4), 2), "val": np.arange(4), "test": np.arange(4)}
    records = {
        split: [ELPVRecord(
            sample_id=f"{split}_{i}", image_path="synthetic-only.png", severity=(0, 1/3, 2/3, 1)[int(y)],
            target=int(y), module_type="mono", split=split, group_id=f"g_{split}_{i}", sha256="synthetic",
        ) for i, y in enumerate(labels[split])]
        for split in ("train", "val", "test")
    }
    config = {"image_size": 64, "seed": 42, "batch_size": 4, "epochs": 1, "patience": 1}
    provenance = {"split_policy": "synthetic smoke split", "split_unit": "synthetic groups",
                  "split_manifest_sha256": "synthetic", "labels_csv_sha256": "synthetic"}
    result = train_resnet18(images, labels, records, tmp_path, 42, 0.8, config, provenance, "cpu")
    assert (tmp_path / "resnet18/best_model.pt").exists()
    assert result["best_epoch"] == 1
    assert result["test"]["n_samples"] == 4
