"""Leakage-checked ELPV experiment input preparation for Phase 5.

ELPV labels are ordinal severity proxies, not physical defect classes. This
module requires the exact local split artifact pinned by the tracked summary.
Raw data and the complete split manifest remain outside version control.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from wameed.data.loaders import ELPVDatasetAdapter
from wameed.data.splits import validate_split_manifest

SEVERITY_LEVELS = (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0)
SEVERITY_TOLERANCE = 5e-3
SPLIT_NAMES = ("train", "val", "test")


class Phase5DataError(RuntimeError):
    """Raised when ELPV data or its pinned split is not safe for training."""


@dataclass(frozen=True)
class ELPVRecord:
    sample_id: str
    image_path: str
    severity: float
    target: int
    module_type: str
    split: str
    group_id: str
    sha256: str


def severity_to_target(value: float, tolerance: float = SEVERITY_TOLERANCE) -> int:
    """Map a native ELPV score to an ordered target without changing the raw label."""
    try:
        score = float(value)
    except (TypeError, ValueError) as exc:
        raise Phase5DataError(f"ELPV severity must be numeric, got {value!r}") from exc
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
        raise Phase5DataError(f"ELPV severity must be finite and within [0, 1], got {value!r}")
    distances = [abs(score - level) for level in SEVERITY_LEVELS]
    target = int(np.argmin(distances))
    if distances[target] > tolerance:
        raise Phase5DataError(
            f"unsupported ELPV severity {score!r}; expected 0, 1/3, 2/3, 1 "
            "(absolute tolerance 0.005)"
        )
    return target


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_elpv_experiment_data(
    root: str | Path,
    split_manifest_path: str | Path,
    split_summary_path: str | Path,
    class_distribution_path: str | Path | None = None,
) -> tuple[dict[str, list[ELPVRecord]], dict[str, Any]]:
    """Load ELPV after proving pinned split, coverage and exact-hash integrity."""
    root = Path(root).resolve()
    split_path = Path(split_manifest_path).resolve()
    summary_path = Path(split_summary_path).resolve()
    if not root.is_dir():
        raise Phase5DataError(f"ELPV root does not exist: {root}")
    if not split_path.is_file():
        raise Phase5DataError(
            f"full local ELPV split manifest not found: {split_path}. "
            "Run scripts/data_audit/make_elpv_splits.py with the authorized ELPV copy."
        )
    if not summary_path.is_file():
        raise Phase5DataError(f"tracked split summary not found: {summary_path}")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    split_hash = _sha256_file(split_path)
    expected_hash = summary.get("split_manifest_sha256")
    if not expected_hash or split_hash != expected_hash:
        raise Phase5DataError(
            "local split manifest SHA-256 does not match the tracked summary "
            f"(expected {expected_hash!r}, got {split_hash!r}); regenerate and review it"
        )
    manifest = json.loads(split_path.read_text(encoding="utf-8"))
    if manifest.get("dataset_id") != "elpv":
        raise Phase5DataError("split manifest dataset_id must be 'elpv'")
    if tuple(manifest.get("split_sample_ids", {}).keys()) != SPLIT_NAMES:
        raise Phase5DataError(f"split manifest must contain exactly {SPLIT_NAMES} in that order")
    if manifest.get("validation_errors"):
        raise Phase5DataError(f"split manifest contains recorded errors: {manifest['validation_errors']}")

    adapter = ELPVDatasetAdapter(root)
    samples = adapter.load()
    sample_ids = [sample.sample_id for sample in samples]
    if len(sample_ids) != len(set(sample_ids)):
        raise Phase5DataError("ELPV labels contain duplicate sample IDs")
    dataset_manifest = adapter.build_manifest()
    if len(samples) != int(summary.get("n_samples", -1)):
        raise Phase5DataError("ELPV sample count differs from the pinned split summary")

    if class_distribution_path is not None:
        distribution_path = Path(class_distribution_path)
        if not distribution_path.is_file():
            raise Phase5DataError(f"committed class distribution manifest not found: {distribution_path}")
        tracked = json.loads(distribution_path.read_text(encoding="utf-8"))
        if dataset_manifest["labels_csv_sha256"] != tracked.get("labels_csv_sha256"):
            raise Phase5DataError("labels.csv SHA-256 differs from committed ELPV audit metadata")
        if int(tracked.get("n_samples", -1)) != len(samples):
            raise Phase5DataError("ELPV sample count differs from committed class distribution metadata")
        if tracked.get("defect_probability_distribution") != dataset_manifest.get("defect_probability_distribution"):
            raise Phase5DataError("ELPV severity distribution differs from committed audit metadata")
        if tracked.get("module_type_distribution") != dataset_manifest.get("module_type_distribution"):
            raise Phase5DataError("ELPV module_type distribution differs from committed audit metadata")
    if dataset_manifest.get("unexpected_probability_values"):
        raise Phase5DataError(
            "ELPV contains unsupported severity values: "
            f"{dataset_manifest['unexpected_probability_values'][:10]}"
        )
    if manifest.get("n_samples") != len(samples):
        raise Phase5DataError("full split manifest n_samples does not match loaded data")
    expected_sizes = {name: len(manifest["split_sample_ids"].get(name, [])) for name in SPLIT_NAMES}
    if summary.get("split_sizes") and summary["split_sizes"] != expected_sizes:
        raise Phase5DataError("split partition sizes differ from tracked split summary")

    # Refuse labels that escape the declared dataset root, including symlink targets.
    for sample in samples:
        if not sample.image_path:
            raise Phase5DataError(f"sample has no image path: {sample.sample_id}")
        image_path = Path(sample.image_path).resolve()
        try:
            image_path.relative_to(root)
        except ValueError as exc:
            raise Phase5DataError(
                f"image path escapes the ELPV root for {sample.sample_id}: {image_path}"
            ) from exc
        if not image_path.is_file():
            raise Phase5DataError(f"image file is missing for {sample.sample_id}: {image_path}")
        sample.sha256 = _sha256_file(image_path)
    errors = validate_split_manifest(manifest, samples)
    if errors:
        raise Phase5DataError("split manifest failed validation: " + "; ".join(errors[:12]))

    split_ids = manifest["split_sample_ids"]
    if set(split_ids) != set(SPLIT_NAMES):
        raise Phase5DataError(f"unexpected split names: {sorted(split_ids)}")
    all_ids = [sample_id for name in SPLIT_NAMES for sample_id in split_ids[name]]
    if len(all_ids) != len(set(all_ids)) or set(all_ids) != {s.sample_id for s in samples}:
        raise Phase5DataError("train/val/test partitions must cover each sample exactly once")

    sample_by_id = {sample.sample_id: sample for sample in samples}
    sample_to_group = manifest.get("sample_to_group", {})
    group_assignment = manifest.get("group_assignment", {})
    if set(sample_to_group) != set(sample_by_id):
        raise Phase5DataError("sample_to_group must map every sample exactly once")
    expected_group_ids = set(sample_to_group.values())
    if set(group_assignment) != expected_group_ids:
        raise Phase5DataError("group_assignment keys must exactly match sample_to_group groups")
    actual_group_splits: dict[str, str] = {}
    records: dict[str, list[ELPVRecord]] = {name: [] for name in SPLIT_NAMES}
    split_class_counts: dict[str, dict[str, int]] = {}
    for split_name in SPLIT_NAMES:
        counts = {str(i): 0 for i in range(len(SEVERITY_LEVELS))}
        for sample_id in split_ids[split_name]:
            sample = sample_by_id[sample_id]
            try:
                severity = float(sample.native_labels["defect_probability"])
                target = severity_to_target(severity)
            except (KeyError, TypeError, ValueError, Phase5DataError) as exc:
                raise Phase5DataError(f"invalid severity label for {sample_id}: {exc}") from exc
            module_type = str(sample.native_labels.get("module_type", ""))
            if module_type not in {"mono", "poly"}:
                raise Phase5DataError(f"unexpected module_type for {sample_id}: {module_type!r}")
            group_id = str(sample_to_group[sample_id])
            previous_split = actual_group_splits.setdefault(group_id, split_name)
            if previous_split != split_name:
                raise Phase5DataError(f"group {group_id} crosses partitions: {previous_split} and {split_name}")
            if group_assignment.get(group_id) != split_name:
                raise Phase5DataError(f"group assignment mismatch for {sample_id} ({group_id})")
            records[split_name].append(ELPVRecord(
                sample_id=sample_id, image_path=str(sample.image_path), severity=severity,
                target=target, module_type=module_type, split=split_name,
                group_id=group_id, sha256=str(sample.sha256),
            ))
            counts[str(target)] += 1
        missing = [level for level, count in counts.items() if count == 0]
        if missing:
            raise Phase5DataError(f"{split_name} split is missing ordinal levels: {missing}")
        split_class_counts[split_name] = counts

    labels_path = root / "labels.csv"
    audit_paths = [labels_path]
    if class_distribution_path and Path(class_distribution_path).is_file():
        audit_paths.append(Path(class_distribution_path))
    dataset_manifest_hash = hashlib.sha256(
        "\n".join(f"{p.name}:{_sha256_file(p)}" for p in audit_paths).encode("utf-8")
    ).hexdigest()
    provenance = {
        "dataset_id": "elpv", "dataset_root": str(root), "n_samples": len(samples),
        "split_sizes": {name: len(records[name]) for name in SPLIT_NAMES},
        "split_class_counts": split_class_counts,
        "split_policy": "deterministic 70/15/15, severity/module_type stratified, near-duplicate groups disjoint",
        "split_unit": "near-duplicate group; NOT module-level (ELPV has no per-image module IDs)",
        "split_manifest_sha256": split_hash,
        "labels_csv_sha256": dataset_manifest["labels_csv_sha256"],
        "dataset_manifest_hash": dataset_manifest_hash,
        "exact_image_hashes_verified": True,
        "split_validation_errors": [],
        "license": "CC BY-NC-SA 4.0 (images): research/non-commercial only",
    }
    return records, provenance


def load_grayscale_images(records: list[ELPVRecord], image_size: int) -> np.ndarray:
    """Load grayscale images using a deterministic resize/normalization path."""
    if image_size < 32:
        raise ValueError("image_size must be at least 32 pixels")
    images = np.empty((len(records), image_size, image_size), dtype=np.float32)
    for index, record in enumerate(records):
        try:
            with Image.open(record.image_path) as image:
                image = image.convert("L").resize(
                    (image_size, image_size), resample=Image.Resampling.LANCZOS
                )
                images[index] = np.asarray(image, dtype=np.float32) / 255.0
        except Exception as exc:
            raise Phase5DataError(f"failed to decode {record.sample_id}: {exc}") from exc
    if not np.isfinite(images).all():
        raise Phase5DataError("image tensor contains non-finite values")
    return images
