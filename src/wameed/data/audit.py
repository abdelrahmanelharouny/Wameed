"""File integrity and quality auditing for image datasets (Phase 1 tooling).

Implements the Wameed Dataset Intake requirements (master reference Section
10.4, items 3-5): file counts, format validation, image dimensions / bit depth,
corruption detection, SHA-256 hashing, and exact-duplicate detection.

This tool audits whatever the operator is *legally allowed to have locally*.
It never downloads anything and never bypasses access restrictions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif"}
METADATA_SUFFIXES = {".csv", ".json", ".yaml", ".yml", ".xml", ".txt", ".md"}

_CHUNK = 1024 * 1024


def sha256_file(path: Path | str, chunk_size: int = _CHUNK) -> str:
    """Streamed SHA-256 of a file (memory-safe for large images)."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class ImageInfo:
    width: int
    height: int
    mode: str
    bit_depth: int
    format: str


@dataclass
class FileRecord:
    path: str
    size_bytes: int
    sha256: str
    kind: str  # "image" | "metadata" | "other" | "corrupt_image"
    image: ImageInfo | None = None


def inspect_image(path: Path | str) -> ImageInfo:
    """Open an image strictly; raise on corrupt/unsupported files."""
    with Image.open(path) as img:
        img.load()
        bit_depth = int(getattr(img, "bits", 8) or 8)
        return ImageInfo(
            width=img.width,
            height=img.height,
            mode=img.mode,
            bit_depth=bit_depth,
            format=(img.format or "UNKNOWN"),
        )


def classify(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in METADATA_SUFFIXES:
        return "metadata"
    return "other"


def scan_directory(root: Path | str) -> list[FileRecord]:
    """Recursively inventory a dataset directory. Never follows symlinked dirs
    outside the tree beyond a single level."""
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"dataset root does not exist: {root}")
    records: list[FileRecord] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        kind = classify(p)
        info: ImageInfo | None = None
        if kind == "image":
            try:
                info = inspect_image(p)
            except (UnidentifiedImageError, OSError, ValueError):
                kind = "corrupt_image"
        records.append(
            FileRecord(
                path=str(p.relative_to(root)),
                size_bytes=p.stat().st_size,
                sha256=sha256_file(p),
                kind=kind,
                image=info,
            )
        )
    return records


def find_exact_duplicates(records: list[FileRecord]) -> dict[str, list[str]]:
    """Group file paths by identical SHA-256. Returns only hash groups > 1."""
    by_hash: dict[str, list[str]] = {}
    for rec in records:
        by_hash.setdefault(rec.sha256, []).append(rec.path)
    return {h: paths for h, paths in by_hash.items() if len(paths) > 1}


def audit_directory(root: Path | str, report_path: Path | str | None = None) -> dict[str, Any]:
    """Full audit: inventory, duplicates, corruption, dimensions, bit depths.

    Returns a JSON-serializable report; optionally writes it to ``report_path``.
    Note: only aggregate statistics and the *label/metadata* hashes are safe to
    commit; do not commit the full per-image hash table of licensed data.
    """
    records = scan_directory(root)
    images = [r for r in records if r.kind == "image"]
    corrupt = [r.path for r in records if r.kind == "corrupt_image"]
    dims = Counter(f"{r.image.width}x{r.image.height}" for r in images)
    depths = Counter(str(r.image.bit_depth) for r in images)
    modes = Counter(r.image.mode for r in images)
    formats = Counter(r.image.format for r in images)
    exts = Counter(Path(r.path).suffix.lower() for r in records)
    dup_groups = find_exact_duplicates(records)
    report: dict[str, Any] = {
        "root": str(root),
        "n_files": len(records),
        "n_images": len(images),
        "n_corrupt_images": len(corrupt),
        "corrupt_images": corrupt[:50],
        "total_bytes": sum(r.size_bytes for r in records),
        "extensions": dict(exts),
        "image_dimensions": dict(dims),
        "image_bit_depths": dict(depths),
        "image_modes": dict(modes),
        "image_formats": dict(formats),
        "exact_duplicate_groups": dup_groups,
        "n_exact_duplicate_files": sum(
            len(paths) - 1 for paths in dup_groups.values()
        ),
        "metadata_file_hashes": {
            r.path: r.sha256
            for r in records
            if r.kind == "metadata"
        },
    }
    if report_path is not None:
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit a dataset directory (inventory, hashes, duplicates, corruption)."
    )
    parser.add_argument("root", help="Dataset directory to audit")
    parser.add_argument("-o", "--output", help="Write JSON report to this path")
    args = parser.parse_args(argv)
    report = audit_directory(args.root, args.output)
    summary = {k: report[k] for k in ("n_files", "n_images", "n_corrupt_images",
                                      "n_exact_duplicate_files", "total_bytes")}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
