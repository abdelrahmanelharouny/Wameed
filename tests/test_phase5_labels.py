"""ELPV severity semantics and Phase 5 data-preflight tests."""
from __future__ import annotations

import hashlib
import json

import pytest
from PIL import Image

from wameed.classification.data import Phase5DataError, load_elpv_experiment_data, severity_to_target
from wameed.data.loaders import ELPVDatasetAdapter


@pytest.mark.parametrize(("native", "target"), [
    (0.0, 0), (0.33, 1), (1 / 3, 1), (0.67, 2), (2 / 3, 2), (1.0, 3),
])
def test_native_elpv_score_representations_map_to_ordered_levels(native, target):
    assert severity_to_target(native) == target


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -0.01, 1.01, 0.5, "not-a-number"])
def test_invalid_or_unmapped_severity_is_rejected(bad):
    with pytest.raises(Phase5DataError):
        severity_to_target(bad)


def test_loader_preserves_fractional_native_values_and_audits_them_as_expected(tmp_path):
    (tmp_path / "images").mkdir()
    values = ["0.0", "0.3333333333333333", "0.6666666666666666", "1.0"]
    rows = []
    for index, value in enumerate(values):
        rel_path = f"images/cell{index:04d}.png"
        Image.new("L", (16, 16), 40 + index * 30).save(tmp_path / rel_path)
        rows.append(f"{rel_path} {value} mono")
    (tmp_path / "labels.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    adapter = ELPVDatasetAdapter(tmp_path)
    samples = adapter.load()
    assert [s.native_labels["defect_probability"] for s in samples] == [0.0, 1 / 3, 2 / 3, 1.0]
    assert adapter.build_manifest()["unexpected_probability_values"] == []


def test_loader_rejects_nonfinite_and_out_of_range_native_scores(tmp_path):
    (tmp_path / "images").mkdir()
    Image.new("L", (8, 8), 100).save(tmp_path / "images/cell.png")
    for score in ("nan", "inf", "-0.1", "1.1"):
        (tmp_path / "labels.csv").write_text(f"images/cell.png {score} mono\n", encoding="utf-8")
        with pytest.raises(Exception, match="finite and within"):
            ELPVDatasetAdapter(tmp_path).load()


def test_split_preflight_requires_exact_manifest_hash_and_complete_classes(tmp_path):
    root = tmp_path / "elpv"
    (root / "images").mkdir(parents=True)
    split_ids, sample_to_group, group_assignment, labels = {"train": [], "val": [], "test": []}, {}, {}, []
    for split in ("train", "val", "test"):
        for level, score in enumerate(("0.0", "0.3333333333333333", "0.6666666666666666", "1.0")):
            sample_id, group = f"elpv_{split}_{level}", f"g_{split}_{level}"
            rel_path = f"images/{split}_{level}.png"
            Image.new("L", (32, 32), 20 + level * 50 + (0 if split == "train" else 7 if split == "val" else 13)).save(root / rel_path)
            labels.append(f"{rel_path} {score} {'mono' if level % 2 == 0 else 'poly'}")
            split_ids[split].append(sample_id)
            sample_to_group[sample_id], group_assignment[group] = group, split
    (root / "labels.csv").write_text("\n".join(labels) + "\n", encoding="utf-8")
    manifest = {"dataset_id": "elpv", "n_samples": 12, "split_sample_ids": split_ids,
                "sample_to_group": sample_to_group, "group_assignment": group_assignment,
                "validation_errors": []}
    manifest_path = tmp_path / "split_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    adapter_manifest = ELPVDatasetAdapter(root).build_manifest()
    class_path = tmp_path / "class_distribution.json"
    class_path.write_text(json.dumps({
        "labels_csv_sha256": adapter_manifest["labels_csv_sha256"], "n_samples": 12,
        "defect_probability_distribution": adapter_manifest["defect_probability_distribution"],
        "module_type_distribution": adapter_manifest["module_type_distribution"],
    }), encoding="utf-8")
    summary_path = tmp_path / "split_summary.json"
    summary_path.write_text(json.dumps({
        "n_samples": 12, "split_manifest_sha256": manifest_sha,
        "split_sizes": {"train": 4, "val": 4, "test": 4},
    }), encoding="utf-8")
    records, provenance = load_elpv_experiment_data(root, manifest_path, summary_path, class_path)
    assert [len(records[name]) for name in ("train", "val", "test")] == [4, 4, 4]
    assert provenance["exact_image_hashes_verified"] is True
    assert "NOT module-level" in provenance["split_unit"]
    manifest_path.write_text(manifest_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(Phase5DataError, match="SHA-256"):
        load_elpv_experiment_data(root, manifest_path, summary_path, class_path)
