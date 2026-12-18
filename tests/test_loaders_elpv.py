"""ELPV adapter tests with a synthetic mini-dataset mirroring the real layout."""
from __future__ import annotations

import pytest
from PIL import Image

from wameed.data.loaders import DatasetError, ELPVDatasetAdapter


@pytest.fixture
def mini_elpv(tmp_path):
    (tmp_path / "images").mkdir()
    rows = [("images/cell0001.png", "1.0", "mono"),
            ("images/cell0002.png", "0.3333333333333333", "poly"),
            ("images/cell0003.png", "0.0", "mono")]
    for rel_path, _, _ in rows:
        Image.new("L", (32, 32), 128).save(tmp_path / rel_path)
    (tmp_path / "labels.csv").write_text(
        "\n".join(f"{path}  {score}  {kind}" for path, score, kind in rows) + "\n",
        encoding="utf-8",
    )
    return tmp_path


def test_load_samples_with_native_labels(mini_elpv):
    samples = ELPVDatasetAdapter(mini_elpv).load()
    assert len(samples) == 3
    assert samples[0].sample_id == "elpv_cell0001"
    assert samples[0].source == "elpv"
    assert samples[0].native_labels == {"defect_probability": 1.0, "module_type": "mono"}
    assert samples[1].native_labels["defect_probability"] == 1 / 3
    assert all(sample.validate() == [] for sample in samples)


def test_manifest_counts_hash_and_fractional_bins(mini_elpv):
    manifest = ELPVDatasetAdapter(mini_elpv).build_manifest()
    assert manifest["n_samples"] == 3
    assert manifest["defect_probability_distribution"] == {
        "0.0": 1, "0.3333333333333333": 1, "1.0": 1}
    assert manifest["module_type_distribution"] == {"mono": 2, "poly": 1}
    assert len(manifest["labels_csv_sha256"]) == 64
    assert manifest["unexpected_probability_values"] == []


def test_middle_bin_aliases_are_not_flagged_unexpected(mini_elpv):
    labels = mini_elpv / "labels.csv"
    labels.write_text(labels.read_text(encoding="utf-8").replace("0.3333333333333333", "0.33"), encoding="utf-8")
    manifest = ELPVDatasetAdapter(mini_elpv).build_manifest()
    assert manifest["unexpected_probability_values"] == []


def test_missing_image_raises(mini_elpv):
    (mini_elpv / "images" / "cell0003.png").unlink()
    with pytest.raises(DatasetError, match="missing image"):
        ELPVDatasetAdapter(mini_elpv).load()


def test_bad_probability_raises(mini_elpv):
    lines = (mini_elpv / "labels.csv").read_text(encoding="utf-8").splitlines()
    lines[0] = "images/cell0001.png  abc  mono"
    (mini_elpv / "labels.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="non-numeric probability"):
        ELPVDatasetAdapter(mini_elpv).load()


def test_nonfinite_or_out_of_range_probability_raises(mini_elpv):
    original = (mini_elpv / "labels.csv").read_text(encoding="utf-8").splitlines()
    for raw in ("nan", "inf", "-0.1", "1.1"):
        lines = list(original)
        fields = lines[0].split()
        fields[1] = raw
        lines[0] = "  ".join(fields)
        (mini_elpv / "labels.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        with pytest.raises(DatasetError, match="finite and within"):
            ELPVDatasetAdapter(mini_elpv).load()


def test_bad_module_type_raises(mini_elpv):
    lines = (mini_elpv / "labels.csv").read_text(encoding="utf-8").splitlines()
    lines[1] = "images/cell0002.png  0.33  single"
    (mini_elpv / "labels.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="unexpected module type"):
        ELPVDatasetAdapter(mini_elpv).load()


def test_missing_root_raises(tmp_path):
    with pytest.raises(DatasetError, match="does not exist"):
        ELPVDatasetAdapter(tmp_path / "ghost")
