"""ELPV adapter tests with a synthetic mini-dataset mirroring the real layout."""
from __future__ import annotations

import pytest
from PIL import Image

from wameed.data.loaders import ELPVDatasetAdapter, DatasetError


@pytest.fixture
def mini_elpv(tmp_path):
    (tmp_path / "images").mkdir()
    labels_rows = [
        ("images/cell0001.png", "1.0", "mono"),
        ("images/cell0002.png", "0.33", "poly"),
        ("images/cell0003.png", "0.0", "mono"),
    ]
    for rel, _, _ in labels_rows:
        Image.new("L", (32, 32), 128).save(tmp_path / rel)
    (tmp_path / "labels.csv").write_text(
        "\n".join(f"{p}  {v}  {t}" for p, v, t in labels_rows) + "\n", encoding="utf-8"
    )
    return tmp_path


def test_load_samples_with_native_labels(mini_elpv):
    adapter = ELPVDatasetAdapter(mini_elpv)
    samples = adapter.load()
    assert len(samples) == 3
    s0 = samples[0]
    assert s0.sample_id == "elpv_cell0001"
    assert s0.source == "elpv"
    assert s0.native_labels == {"defect_probability": 1.0, "module_type": "mono"}
    for s in samples:
        assert s.validate() == []


def test_manifest_counts_and_hash(mini_elpv):
    adapter = ELPVDatasetAdapter(mini_elpv)
    manifest = adapter.build_manifest()
    assert manifest["n_samples"] == 3
    assert manifest["defect_probability_distribution"] == {"0.0": 1, "0.33": 1, "1.0": 1}
    assert manifest["module_type_distribution"] == {"mono": 2, "poly": 1}
    assert len(manifest["labels_csv_sha256"]) == 64
    assert manifest["unexpected_probability_values"] == []


def test_missing_image_raises(mini_elpv):
    (mini_elpv / "images" / "cell0003.png").unlink()
    adapter = ELPVDatasetAdapter(mini_elpv)
    with pytest.raises(DatasetError, match="missing image"):
        adapter.load()


def test_bad_probability_raises(mini_elpv):
    lines = (mini_elpv / "labels.csv").read_text().splitlines()
    lines[0] = "images/cell0001.png  abc  mono"
    (mini_elpv / "labels.csv").write_text("\n".join(lines) + "\n")
    adapter = ELPVDatasetAdapter(mini_elpv)
    with pytest.raises(DatasetError, match="non-numeric probability"):
        adapter.load()


def test_bad_module_type_raises(mini_elpv):
    lines = (mini_elpv / "labels.csv").read_text().splitlines()
    lines[1] = "images/cell0002.png  0.33  single"
    (mini_elpv / "labels.csv").write_text("\n".join(lines) + "\n")
    adapter = ELPVDatasetAdapter(mini_elpv)
    with pytest.raises(DatasetError, match="unexpected module type"):
        adapter.load()


def test_missing_root_raises(tmp_path):
    with pytest.raises(DatasetError, match="does not exist"):
        ELPVDatasetAdapter(tmp_path / "ghost")
