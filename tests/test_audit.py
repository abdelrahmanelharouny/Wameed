"""Phase 1 audit tooling tests: hashing, corruption, duplicates, inventory."""
from __future__ import annotations

import json

from PIL import Image

from wameed.data.audit import audit_directory, find_exact_duplicates, scan_directory, sha256_file


def _write_png(path, size=(8, 8), color=0):
    Image.new("L", size, color).save(path)


def test_sha256_is_stable_and_sensitive(tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    _write_png(a, color=10)
    _write_png(b, color=20)
    h1 = sha256_file(a)
    assert h1 == sha256_file(a)
    assert h1 != sha256_file(b)


def test_scan_detects_duplicates_and_corruption(tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    c = tmp_path / "c.png"
    bad = tmp_path / "corrupt.png"
    meta = tmp_path / "labels.csv"
    _write_png(a)
    _write_png(b)  # identical content -> duplicate
    Image.new("L", (8, 8), 5).save(c)  # unique content
    bad.write_bytes(b"not-an-image-at-all")
    meta.write_text("path prob type\n", encoding="utf-8")

    records = scan_directory(tmp_path)
    assert len(records) == 5
    dups = find_exact_duplicates(records)
    assert len(dups) == 1
    dup_paths = list(dups.values())[0]
    assert sorted(dup_paths) == ["a.png", "b.png"]
    kinds = {r.path: r.kind for r in records}
    assert kinds["corrupt.png"] == "corrupt_image"
    assert kinds["labels.csv"] == "metadata"


def test_audit_directory_report(tmp_path):
    _write_png(tmp_path / "x.png", size=(16, 16))
    report = audit_directory(tmp_path, tmp_path / "report.json")
    assert report["n_images"] == 1
    assert report["n_corrupt_images"] == 0
    assert report["image_dimensions"] == {"16x16": 1}
    assert report["image_bit_depths"] == {"8": 1}
    saved = json.loads((tmp_path / "report.json").read_text())
    assert saved["n_files"] == report["n_files"]


def test_audit_missing_root_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        audit_directory(tmp_path / "nope")
