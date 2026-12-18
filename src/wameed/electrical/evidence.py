"""Hash-checked evidence-manifest runners for topology and electrical comparison."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ..common import write_json
from .graph import analyze_conductor_graph
from .power import ElectricalMeasurement, compare_measured_power


class EvidenceManifestError(RuntimeError):
    """Raised when an evidence manifest is missing, unsafe or inconsistent."""


def _load_manifest(path: str | Path, expected_schema: str) -> tuple[Path, dict]:
    manifest_path = Path(path).expanduser().resolve()
    if not manifest_path.is_file():
        raise EvidenceManifestError(f"manifest not found: {manifest_path}")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceManifestError(f"cannot read manifest {manifest_path}: {exc}") from exc
    if payload.get("schema_version") != expected_schema:
        raise EvidenceManifestError(
            f"expected schema_version {expected_schema!r}, got {payload.get('schema_version')!r}"
        )
    return manifest_path.parent, payload


def _verified_file(root: Path, relative: str, expected_hash: str, label: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise EvidenceManifestError(f"{label} path is required")
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise EvidenceManifestError(
            f"{label} path escapes the manifest directory: {relative}"
        ) from exc
    if not path.is_file():
        raise EvidenceManifestError(f"{label} file does not exist: {path}")
    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
        raise EvidenceManifestError(f"{label} must include a SHA-256 digest")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected_hash.lower():
        raise EvidenceManifestError(f"{label} SHA-256 mismatch: {relative}")
    return path


def _read_mask(path: Path) -> np.ndarray:
    try:
        with Image.open(path) as image:
            return np.asarray(image.convert("L"), dtype=np.uint8)
    except Exception as exc:
        raise EvidenceManifestError(f"cannot decode annotation mask {path}: {exc}") from exc


def validate_topology_manifest(manifest_path: str | Path) -> dict:
    """Validate and evaluate reviewed finger/busbar masks without writing an artifact."""
    root, manifest = _load_manifest(
        manifest_path, "wameed.topology-annotations.v1"
    )
    samples = manifest.get("samples")
    if not isinstance(samples, list) or not samples:
        raise EvidenceManifestError("topology manifest must contain a non-empty samples list")
    results = []
    seen_ids = set()
    for item in samples:
        sample_id = item.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id.strip() or sample_id in seen_ids:
            raise EvidenceManifestError("each topology sample needs a unique non-empty sample_id")
        seen_ids.add(sample_id)
        if item.get("annotation_status") != "REVIEWED" or not item.get("reviewer_id"):
            raise EvidenceManifestError(
                f"topology sample {sample_id} is not independently marked REVIEWED"
            )
        finger_path = _verified_file(
            root, item.get("finger_mask"), item.get("finger_mask_sha256"), "finger mask"
        )
        busbar_path = _verified_file(
            root, item.get("busbar_mask"), item.get("busbar_mask_sha256"), "busbar mask"
        )
        interruption_path = None
        if item.get("reviewed_interruption_mask") is not None:
            if item.get("interruption_review_status") != "REVIEWED":
                raise EvidenceManifestError(
                    f"interruption mask for {sample_id} must be independently marked REVIEWED"
                )
            interruption_path = _verified_file(
                root, item.get("reviewed_interruption_mask"),
                item.get("reviewed_interruption_mask_sha256"), "reviewed interruption mask"
            )
        result = analyze_conductor_graph(
            _read_mask(finger_path),
            _read_mask(busbar_path),
            reviewed_interruption_mask=(
                _read_mask(interruption_path) if interruption_path is not None else None
            ),
            connectivity=int(item.get("connectivity", 8)),
        )
        results.append({
            "sample_id": sample_id,
            "reviewer_id": item["reviewer_id"],
            "result": result,
        })
    report = {
        "schema_version": "wameed.topology-evidence-report.v1",
        "source_manifest": str(Path(manifest_path).resolve()),
        "sample_count": len(results),
        "review_status": "REVIEW_REQUIRED",
        "electrical_state": "NOT_MEASURED",
        "c06_asserted": False,
        "results": results,
    }
    return report


def evaluate_topology_manifest(manifest_path: str | Path, output_path: str | Path) -> dict:
    """Evaluate separately reviewed finger/busbar masks; never assert electrical state."""
    report = validate_topology_manifest(manifest_path)
    write_json(output_path, report, allow_nan=False)
    return report


def validate_electrical_manifest(manifest_path: str | Path) -> dict:
    """Validate paired electrical operating points without writing an artifact."""
    _, manifest = _load_manifest(
        manifest_path, "wameed.electrical-measurement-pairs.v1"
    )
    pairs = manifest.get("pairs")
    if not isinstance(pairs, list) or not pairs:
        raise EvidenceManifestError("electrical manifest must contain a non-empty pairs list")
    results = []
    seen_ids = set()
    for item in pairs:
        pair_id = item.get("pair_id")
        if not isinstance(pair_id, str) or not pair_id.strip() or pair_id in seen_ids:
            raise EvidenceManifestError("each electrical pair needs a unique non-empty pair_id")
        seen_ids.add(pair_id)
        try:
            reference = ElectricalMeasurement(**item["reference"])
            observed = ElectricalMeasurement(**item["observed"])
            comparison = compare_measured_power(reference, observed)
        except (KeyError, TypeError, ValueError) as exc:
            raise EvidenceManifestError(f"electrical pair {pair_id} is invalid: {exc}") from exc
        results.append({"pair_id": pair_id, "comparison": comparison})
    report = {
        "schema_version": "wameed.electrical-evidence-report.v1",
        "source_manifest": str(Path(manifest_path).resolve()),
        "pair_count": len(results),
        "comparison_status": "MEASURED_COMPARABLE",
        "visual_power_model_enabled": False,
        "results": results,
    }
    return report



def compare_electrical_manifest(manifest_path: str | Path, output_path: str | Path) -> dict:
    """Compare explicitly paired electrical operating points with matched provenance."""
    report = validate_electrical_manifest(manifest_path)
    write_json(output_path, report, allow_nan=False)
    return report
