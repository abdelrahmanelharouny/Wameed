from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace


def _load_script(module_name: str, relative_path: str):
    script_path = Path(__file__).resolve().parents[1] / relative_path
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load script module from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


audit_elpv = _load_script("wameed_test_audit_elpv", "scripts/data_audit/audit_elpv.py")
audit_supsi = _load_script("wameed_test_audit_supsi", "scripts/data_audit/audit_supsi.py")
make_elpv_splits = _load_script(
    "wameed_test_make_elpv_splits", "scripts/data_audit/make_elpv_splits.py"
)


def test_elpv_audit_writes_to_requested_run_scoped_directories(tmp_path, monkeypatch):
    root = tmp_path / "elpv"
    root.mkdir()
    output = tmp_path / "run" / "elpv_audit"
    summary = tmp_path / "run" / "reports" / "elpv.md"
    monkeypatch.setattr(
        audit_elpv,
        "audit_directory",
        lambda _: {
            "n_files": 1, "n_images": 1, "n_corrupt_images": 0,
            "n_exact_duplicate_files": 0, "image_dimensions": [8, 8],
            "image_bit_depths": [8],
        },
    )

    class FakeELPVDatasetAdapter:
        def __init__(self, path):
            self.path = path

        def load(self):
            return []

        def build_manifest(self):
            return {
                "n_samples": 1,
                "defect_probability_distribution": {"0.0": 1},
                "module_type_distribution": {"mono": 1},
                "labels_csv_sha256": "a" * 64,
            }

    monkeypatch.setattr(audit_elpv, "ELPVDatasetAdapter", FakeELPVDatasetAdapter)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "audit_elpv.py", str(root),
            "--output-dir", str(output),
            "--summary-output", str(summary),
        ],
    )

    assert audit_elpv.main() == 0
    assert (output / "audit_report.json").is_file()
    assert (output / "class_distribution.json").is_file()
    assert summary.is_file()


def test_supsi_audit_writes_to_requested_run_scoped_directories(tmp_path, monkeypatch):
    root = tmp_path / "supsi" / "PV_EL_HDR_BW_Test_DB"
    root.mkdir(parents=True)
    output = tmp_path / "run" / "supsi_audit"
    summary = tmp_path / "run" / "reports" / "supsi.md"
    monkeypatch.setattr(
        audit_supsi,
        "audit_directory",
        lambda _: {
            "n_files": 1, "n_images": 1, "n_corrupt_images": 0,
            "n_exact_duplicate_files": 0, "image_dimensions": [8, 8],
            "image_bit_depths": [8],
        },
    )

    class FakeSUPSIDatasetAdapter:
        def __init__(self, path):
            self.path = path

        def load(self):
            return []

        def build_manifest(self):
            return {
                "n_sets": 1,
                "sets_per_cell": {"cell-a": 1},
                "degradation_level_distribution": {"low": 1},
                "power_output_loss_pct_protocol_stats": {"count": 1},
                "missing_sibling_images": [],
                "physical_specimen_warning": "two-cell POC",
                "power_label_semantics": "protocol output only",
            }

    monkeypatch.setattr(audit_supsi, "SUPSIDatasetAdapter", FakeSUPSIDatasetAdapter)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "audit_supsi.py", str(root),
            "--output-dir", str(output),
            "--summary-output", str(summary),
        ],
    )

    assert audit_supsi.main() == 0
    assert (output / "audit_report.json").is_file()
    assert (output / "dataset_manifest.json").is_file()
    assert summary.is_file()


def test_elpv_split_manifest_uses_requested_output_directory(tmp_path, monkeypatch):
    root = tmp_path / "elpv"
    root.mkdir()
    image = root / "cell.png"
    image.write_bytes(b"synthetic image bytes")
    output = tmp_path / "run" / "elpv_splits"
    sample = SimpleNamespace(
        image_path=image,
        sample_id="cell-001",
        sha256=None,
        metadata={},
        native_labels={"defect_probability": 0.0, "module_type": "mono"},
    )

    class FakeELPVDatasetAdapter:
        def __init__(self, path):
            self.path = path

        def load(self):
            return [sample]

    monkeypatch.setattr(
        make_elpv_splits, "ELPVDatasetAdapter", FakeELPVDatasetAdapter
    )
    monkeypatch.setattr(
        make_elpv_splits,
        "find_near_duplicate_clusters",
        lambda *args, **kwargs: {
            "clusters_gt1": [],
            "n_clusters_gt1": 0,
            "n_images_in_multi_clusters": 0,
        },
    )
    monkeypatch.setattr(
        make_elpv_splits,
        "group_split",
        lambda *args, **kwargs: {
            "n_samples": 1,
            "n_groups": 1,
            "split_sizes": {"train": 1, "val": 0, "test": 0},
            "split_sample_ids": {"train": ["cell-001"], "val": [], "test": []},
            "group_assignment": {"cell-001": "train"},
            "sample_to_group": {"cell-001": "cell-001"},
        },
    )
    monkeypatch.setattr(make_elpv_splits, "validate_split_manifest", lambda *args: [])
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "make_elpv_splits.py", str(root),
            "--output-dir", str(output),
        ],
    )

    assert make_elpv_splits.main() == 0
    assert (output / "near_duplicates.json").is_file()
    assert (output / "split_manifest.json").is_file()
    assert (output / "split_summary.json").is_file()
