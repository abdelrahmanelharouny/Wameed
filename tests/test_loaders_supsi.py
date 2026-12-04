"""SUPSI adapter tests with a synthetic mini-dataset mirroring the real layout,
plus a real-file integration test that runs when the authorized local copy
exists (skipped otherwise — CI-safe)."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from wameed.data.loaders import SUPSIDatasetAdapter
from wameed.data.loaders.base import DatasetError

COLS = [
    "images_set_code", "images_set_name", "EL_file_name", "PV_cell_name",
    "EL_file_Width [px]", "EL_file_Height [px]", "V_EL [V]", "A_EL A]",
    "V_alo_light [V]", "A_alo_light A]", "P_alo_light",
    "Power_output_loss [%] [V*I]", "Degradation_level", "incremental_damage_kind",
    "progressive_damage", "superposed_incremental_EL_damage",
    "New_Damage_Xmin", "New_Damage_Ymin", "New_Damage_Xmax", "New_Damage_Ymax",
    "New_Damage_position_bounding_box",
]


def _png(path: Path, w=40, h=32, seed=0):
    rng = np.random.default_rng(seed)
    Image.fromarray(rng.integers(0, 255, (h, w), dtype=np.uint8)).save(path)


@pytest.fixture
def mini_supsi(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "images" / "EL").mkdir(parents=True)
    (tmp_path / "images" / "BW").mkdir(parents=True)
    (tmp_path / "images" / "HDR").mkdir(parents=True)
    rows = [
        ["set_001", "0.1_D01", "0.1_D01_EL_rt_cr.png", "0.1", "200", "160",
         "6.8", "866", "5.35", "39.2", "209.72", "0", "none", "unknown", "1", "0",
         "0", "0", "200", "160", "[0,200,0,160]"],
        ["set_002", "0.1_D02", "0.1_D02_EL_rt_cr.png", "0.1", "200", "160",
         "6.8", "860", "5.3", "38", "201.4", "4", "light", "mechanical", "1", "0",
         "0", "10", "90", "120", "[0,90,10,120]"],
        ["set_003", "0.2_D00", "0.2_D00_EL_rt_cr.png", "0.2", "200", "160",
         "6.8", "900", "5.4", "40", "216", "0", "none", "unknown", "1", "0",
         "0", "0", "200", "160", "[0,200,0,160]"],
    ]
    with (tmp_path / "data" / "ELPV_DATA_SMALL.CSV").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(COLS)
        writer.writerows(rows)
    for r in rows:
        name = r[2]
        _png(tmp_path / "images" / "EL" / name, seed=1)
        _png(tmp_path / "images" / "BW" / name.replace("_EL_", "_BN_"), seed=2)
        _png(tmp_path / "images" / "HDR" / name.replace("_EL_", "_HDR_"), seed=3)
    return tmp_path


def test_load_all_sets_with_native_labels(mini_supsi):
    adapter = SUPSIDatasetAdapter(mini_supsi)
    samples = adapter.load()
    assert len(samples) == 3
    s0 = samples[0]
    assert s0.sample_id == "supsi_0_1_D01"
    assert s0.source == "supsi_pv_el_hdr_bw"
    assert s0.native_labels["V_EL [V]"] == 6.8
    assert s0.native_labels["P_alo_light"] == 209.72
    assert s0.native_labels["Power_output_loss [%] [V*I]"] == 0.0
    assert s0.native_labels["Degradation_level"] == "none"
    assert s0.native_labels["progressive_damage"] == 1
    assert "protocol" in s0.native_labels["protocol_note"]
    for s in samples:
        assert s.validate() == []
        assert s.metadata["bw_image_path"] and s.metadata["hdr_image_path"]


def test_manifest_counts_and_power_stats(mini_supsi):
    adapter = SUPSIDatasetAdapter(mini_supsi)
    manifest = adapter.build_manifest()
    assert manifest["n_sets"] == 3
    assert manifest["sets_per_cell"] == {"0.1": 2, "0.2": 1}
    assert manifest["degradation_level_distribution"] == {"light": 1, "none": 2}
    stats = manifest["power_output_loss_pct_protocol_stats"]
    assert stats["min"] == 0.0 and stats["max"] == 4.0
    assert manifest["missing_sibling_images"] == {"bw": 0, "hdr": 0}
    assert "TWO physical cells" in manifest["physical_specimen_warning"]
    assert len(manifest["measurement_csv_sha256"]) == 64


def test_missing_el_image_raises(mini_supsi):
    (mini_supsi / "images" / "EL" / "0.1_D01_EL_rt_cr.png").unlink()
    adapter = SUPSIDatasetAdapter(mini_supsi)
    with pytest.raises(DatasetError, match="EL image missing"):
        adapter.load()


def test_duplicate_set_code_raises(mini_supsi):
    lines = (mini_supsi / "data" / "ELPV_DATA_SMALL.CSV").read_text(encoding="utf-8").splitlines()
    lines[2] = lines[2].replace("set_002", "set_001")
    (mini_supsi / "data" / "ELPV_DATA_SMALL.CSV").write_text("\n".join(lines), encoding="utf-8")
    adapter = SUPSIDatasetAdapter(mini_supsi)
    with pytest.raises(DatasetError, match="duplicate set code"):
        adapter.load()


def test_missing_root_raises(tmp_path):
    with pytest.raises(DatasetError, match="does not exist"):
        SUPSIDatasetAdapter(tmp_path / "ghost")


# ---------------------------------------------------------------- integration
REAL_ROOT = (
    Path(__file__).resolve().parents[1] / "data" / "raw" / "supsi" / "PV_EL_HDR_BW_Test_DB"
)


@pytest.mark.skipif(not REAL_ROOT.exists(), reason="authorized SUPSI local copy not present")
def test_real_supsi_integration():
    adapter = SUPSIDatasetAdapter(REAL_ROOT)
    samples = adapter.load()
    assert len(samples) == 84
    cells = {s.metadata["cell_id"] for s in samples}
    assert cells == {"0.1", "0.2"}
    for s in samples:
        assert s.validate() == []
    manifest = adapter.build_manifest()
    assert manifest["sets_per_cell"] == {"0.1": 38, "0.2": 46}
    losses = [s.native_labels["Power_output_loss [%] [V*I]"] for s in samples]
    assert all(0 <= v <= 100 for v in losses if v is not None)
    # every set has EL on disk; BW/HDR siblings resolve per naming convention
    assert all(Path(s.image_path).exists() for s in samples)
    assert manifest["missing_sibling_images"] == {"bw": 0, "hdr": 0}
