"""Auditable evaluation against human-annotated real EL reference captures (Phase 4.3).

The validator does not tune algorithms. It verifies source hashes, evaluates
cell metallization detections against human boxes, and independently measures
module rectification against internal control points that were not used for
boundary fitting. Acceptance criteria are supplied by the reference manifest.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .geometry import GeometryError, detect_module_boundary, rectify, validate_homography_points
from .grid import detect_cell_grid
from .io import convert_to_grayscale, load_image
from .structures import detect_metallization

REFERENCE_VALIDATION_SCHEMA = "wameed.imaging-reference-validation.v1"
MIN_REAL_CELL_REFERENCE_IMAGES = 20
MIN_REAL_MODULE_REFERENCE_IMAGES = 5
MIN_REAL_CAPTURE_GROUPS_PER_KIND = 3


class ReferenceValidationError(ValueError):
    """Invalid reference-validation manifest or source evidence."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_image_path(root: Path, raw_path: Any, sample_id: str) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip() or Path(raw_path).is_absolute():
        raise ReferenceValidationError(f"{sample_id}: image_path must be relative")
    resolved = (root / raw_path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ReferenceValidationError(f"{sample_id}: image_path escapes manifest directory") from exc
    if not resolved.is_file():
        raise ReferenceValidationError(f"{sample_id}: image does not exist: {raw_path}")
    return resolved


def load_reference_validation_manifest(manifest_path: str | Path) -> dict[str, Any]:
    path = Path(manifest_path).expanduser().resolve()
    if not path.is_file():
        raise ReferenceValidationError(f"reference-validation manifest does not exist: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReferenceValidationError(f"cannot read reference-validation manifest: {exc}") from exc
    if not isinstance(payload, dict):
        raise ReferenceValidationError("reference-validation manifest root must be a JSON object")
    if payload.get("schema_version") != REFERENCE_VALIDATION_SCHEMA:
        raise ReferenceValidationError(f"schema_version must be {REFERENCE_VALIDATION_SCHEMA!r}")
    if payload.get("evidence_class") != "real_camera_reference":
        raise ReferenceValidationError(
            "acceptance validation requires evidence_class='real_camera_reference'"
        )
    for field in ("reference_set_id", "camera_profile_id", "annotation_protocol"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            raise ReferenceValidationError(f"manifest field {field!r} is required")
    acceptance = payload.get("acceptance")
    required_acceptance = (
        "min_busbar_f1", "min_finger_f1", "max_geometry_error_px",
        "min_geometry_pass_rate", "iou_threshold",
    )
    if not isinstance(acceptance, dict):
        raise ReferenceValidationError("acceptance must be an object")
    for field in required_acceptance:
        value = acceptance.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ReferenceValidationError(f"acceptance.{field} must be finite numeric")
    for field in ("min_busbar_f1", "min_finger_f1", "min_geometry_pass_rate"):
        if not 0.0 <= float(acceptance[field]) <= 1.0:
            raise ReferenceValidationError(f"acceptance.{field} must be in [0, 1]")
    if not 0.0 < float(acceptance["iou_threshold"]) <= 1.0:
        raise ReferenceValidationError("acceptance.iou_threshold must be in (0, 1]")
    if acceptance["max_geometry_error_px"] <= 0:
        raise ReferenceValidationError("acceptance.max_geometry_error_px must be positive")

    raw_samples = payload.get("samples")
    if not isinstance(raw_samples, list) or not raw_samples:
        raise ReferenceValidationError("samples must be a non-empty list")
    root = path.parent.resolve()
    ids: set[str] = set()
    hashes: set[str] = set()
    samples = []
    for index, raw in enumerate(raw_samples):
        if not isinstance(raw, dict):
            raise ReferenceValidationError(f"samples[{index}] must be an object")
        sample = dict(raw)
        sample_id = sample.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id.strip() or sample_id in ids:
            raise ReferenceValidationError(f"samples[{index}].sample_id must be unique and non-empty")
        ids.add(sample_id)
        if not isinstance(sample.get("capture_group_id"), str) or not sample["capture_group_id"].strip():
            raise ReferenceValidationError(f"{sample_id}: capture_group_id is required")
        image_path = _safe_image_path(root, sample.get("image_path"), sample_id)
        expected_hash = sample.get("sha256")
        if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise ReferenceValidationError(
                f"{sample_id}: sha256 must be a lowercase SHA-256 digest"
            )
        actual_hash = _sha256(image_path)
        if actual_hash != expected_hash:
            raise ReferenceValidationError(f"{sample_id}: SHA-256 mismatch")
        if actual_hash in hashes:
            raise ReferenceValidationError(f"{sample_id}: duplicate image content in reference set")
        hashes.add(actual_hash)
        kind = sample.get("kind")
        if kind == "cell":
            annotations = sample.get("annotations")
            if not isinstance(annotations, dict):
                raise ReferenceValidationError(f"{sample_id}: cell annotations are required")
            for category in ("busbars", "fingers"):
                boxes = annotations.get(category)
                if not isinstance(boxes, list):
                    raise ReferenceValidationError(f"{sample_id}: annotations.{category} must be a list")
                for box in boxes:
                    if (not isinstance(box, list) or len(box) != 4
                            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                   or not math.isfinite(v) for v in box)
                            or box[2] <= 0 or box[3] <= 0):
                        raise ReferenceValidationError(
                            f"{sample_id}: every {category} box must be finite [x,y,w,h] with positive size"
                        )
        elif kind == "module":
            if sample.get("independent_control_points") is not True:
                raise ReferenceValidationError(
                    f"{sample_id}: independent_control_points must be explicitly true"
                )
            if not isinstance(sample.get("annotation_method"), str) or not sample["annotation_method"].strip():
                raise ReferenceValidationError(f"{sample_id}: annotation_method is required")
            size = sample.get("output_size")
            if (not isinstance(size, list) or len(size) != 2
                    or any(isinstance(v, bool) or not isinstance(v, int) or v < 8 for v in size)):
                raise ReferenceValidationError(f"{sample_id}: output_size must be [width,height], each >= 8")
            points = sample.get("control_points")
            if not isinstance(points, list) or len(points) < 4:
                raise ReferenceValidationError(f"{sample_id}: at least four independent control_points are required")
            for point in points:
                if not isinstance(point, dict):
                    raise ReferenceValidationError(f"{sample_id}: control point must be an object")
                for key in ("source_xy", "rectified_xy"):
                    pair = point.get(key)
                    if (not isinstance(pair, list) or len(pair) != 2
                            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                   or not math.isfinite(v) for v in pair)):
                        raise ReferenceValidationError(f"{sample_id}: control_points.{key} must be finite [x,y]")
            source_points = np.asarray([point["source_xy"] for point in points], dtype=np.float64)
            rectified_points = np.asarray([point["rectified_xy"] for point in points], dtype=np.float64)
            if (len({tuple(point) for point in source_points.tolist()}) < 4
                    or len({tuple(point) for point in rectified_points.tolist()}) < 4
                    or np.linalg.matrix_rank(source_points - source_points.mean(axis=0)) < 2
                    or np.linalg.matrix_rank(rectified_points - rectified_points.mean(axis=0)) < 2):
                raise ReferenceValidationError(
                    f"{sample_id}: control points must contain at least four unique, non-collinear pairs"
                )
            for field in ("expected_rows", "expected_cols", "min_cell_size_px"):
                value = sample.get(field)
                if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                    raise ReferenceValidationError(f"{sample_id}: {field} must be a positive integer")
        else:
            raise ReferenceValidationError(f"{sample_id}: kind must be cell or module")
        sample["_resolved_image_path"] = image_path
        samples.append(sample)

    required_kinds = payload.get("required_kinds", ["cell", "module"])
    if (not isinstance(required_kinds, list) or not required_kinds
            or any(not isinstance(kind, str) for kind in required_kinds)
            or not set(required_kinds).issubset({"cell", "module"})):
        raise ReferenceValidationError("required_kinds must contain cell and/or module")
    available = {sample["kind"] for sample in samples}
    missing = set(required_kinds) - available
    if missing:
        raise ReferenceValidationError(f"reference set is missing required kinds: {sorted(missing)}")
    minimum_samples = {
        "cell": MIN_REAL_CELL_REFERENCE_IMAGES,
        "module": MIN_REAL_MODULE_REFERENCE_IMAGES,
    }
    for kind in required_kinds:
        kind_samples = [sample for sample in samples if sample["kind"] == kind]
        group_count = len({sample["capture_group_id"] for sample in kind_samples})
        if len(kind_samples) < minimum_samples[kind]:
            raise ReferenceValidationError(
                f"real {kind} validation requires at least {minimum_samples[kind]} unique images; "
                f"got {len(kind_samples)}"
            )
        if group_count < MIN_REAL_CAPTURE_GROUPS_PER_KIND:
            raise ReferenceValidationError(
                f"real {kind} validation requires at least {MIN_REAL_CAPTURE_GROUPS_PER_KIND} "
                f"independent capture groups; got {group_count}"
            )
    return {
        "manifest": payload,
        "manifest_sha256": _sha256(path),
        "samples": samples,
        "root": root,
    }


def box_iou(left: list[float], right: list[float]) -> float:
    """Intersection-over-union for [x,y,width,height] boxes."""
    lx, ly, lw, lh = left
    rx, ry, rw, rh = right
    x1, y1 = max(lx, rx), max(ly, ry)
    x2, y2 = min(lx + lw, rx + rw), min(ly + lh, ry + rh)
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = lw * lh + rw * rh - intersection
    return intersection / union if union > 0 else 0.0


def match_boxes(
    predicted: list[list[float]],
    reference: list[list[float]],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Maximum-cardinality one-to-one IoU matching without SciPy dependency."""
    if not math.isfinite(iou_threshold) or not 0.0 < iou_threshold <= 1.0:
        raise ValueError("iou_threshold must be finite and in (0, 1]")
    adjacency: dict[int, list[tuple[float, int]]] = {}
    for pred_index, pred_box in enumerate(predicted):
        matches = []
        for ref_index, ref_box in enumerate(reference):
            overlap = box_iou(pred_box, ref_box)
            if overlap >= iou_threshold:
                matches.append((overlap, ref_index))
        adjacency[pred_index] = sorted(matches, reverse=True)

    # Augmenting paths avoid the cardinality failures possible with a greedy
    # global-IoU sort (one locally-best match can otherwise block two valid
    # matches). Among alternatives, higher-IoU edges are tried first.
    reference_to_prediction: dict[int, tuple[int, float]] = {}

    def augment(pred_index: int, seen_references: set[int]) -> bool:
        for overlap, ref_index in adjacency[pred_index]:
            if ref_index in seen_references:
                continue
            seen_references.add(ref_index)
            previous = reference_to_prediction.get(ref_index)
            if previous is None or augment(previous[0], seen_references):
                reference_to_prediction[ref_index] = (pred_index, overlap)
                return True
        return False

    prediction_order = sorted(
        adjacency,
        key=lambda index: (len(adjacency[index]), -adjacency[index][0][0] if adjacency[index] else 0.0),
    )
    for pred_index in prediction_order:
        augment(pred_index, set())

    matched_ious = [item[1] for item in reference_to_prediction.values()]
    tp = len(matched_ious)
    fp = len(predicted) - tp
    fn = len(reference) - tp
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "mean_matched_iou": round(float(np.mean(matched_ious)), 6) if matched_ious else None,
        "iou_threshold": iou_threshold,
    }


def _aggregate_counts(rows: list[dict[str, Any]], category: str) -> dict[str, Any]:
    tp = sum(row[category]["tp"] for row in rows)
    fp = sum(row[category]["fp"] for row in rows)
    fn = sum(row[category]["fn"] for row in rows)
    precision = tp / (tp + fp) if tp + fp else 1.0
    # Undefined recall when the reference set contains no objects is not a
    # perfect score; report zero so acceptance cannot pass vacuously.
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def validate_imaging_reference_set(manifest_path: str | Path) -> dict[str, Any]:
    """Run the declared cell and module acceptance tests on verified real data."""
    loaded = load_reference_validation_manifest(manifest_path)
    manifest = loaded["manifest"]
    acceptance = manifest["acceptance"]
    cell_rows: list[dict[str, Any]] = []
    geometry_rows: list[dict[str, Any]] = []
    sample_rows: list[dict[str, Any]] = []

    for sample in loaded["samples"]:
        validated = load_image(sample["_resolved_image_path"], image_id=sample["sample_id"])
        gray, _ = convert_to_grayscale(validated.image)
        if sample["kind"] == "cell":
            image_h, image_w = gray.shape[:2]
            for category in ("busbars", "fingers"):
                for box in sample["annotations"][category]:
                    x, y, width, height = box
                    if x < 0 or y < 0 or x + width > image_w or y + height > image_h:
                        raise ReferenceValidationError(
                            f"{sample['sample_id']}: {category} annotation lies outside "
                            f"the {image_w}x{image_h} source image"
                        )
            result = detect_metallization(
                gray,
                min_busbar_width_px=sample.get("min_busbar_width_px"),
                tophat_kernel_px=sample.get("tophat_kernel_px", 11),
                response_threshold=sample.get("response_threshold", 10.0),
            )
            metrics = {}
            for category in ("busbars", "fingers"):
                predicted = [record["bbox"] for record in result[category]["records"]]
                reference = sample["annotations"][category]
                metrics[category] = match_boxes(
                    predicted, reference, iou_threshold=float(acceptance["iou_threshold"])
                )
            row = {
                "sample_id": sample["sample_id"],
                "kind": "cell",
                "busbar_count_predicted": result["busbars"]["n"],
                "busbar_count_reference": len(sample["annotations"]["busbars"]),
                "finger_count_predicted": result["fingers"]["n"],
                "finger_count_reference": len(sample["annotations"]["fingers"]),
                **metrics,
                "detection_quality": {
                    "busbars": result["busbars"]["quality_summary"],
                    "fingers": result["fingers"]["quality_summary"],
                },
            }
            cell_rows.append(row)
            sample_rows.append(row)
        else:
            boundary = detect_module_boundary(gray)
            if not boundary["found"] or boundary.get("fallback_used"):
                row = {
                    "sample_id": sample["sample_id"],
                    "kind": "module",
                    "accepted": False,
                    "reason": "module boundary not detected; image-frame fallback is not accepted as real geometry evidence",
                }
            else:
                points = sample["control_points"]
                source_points = np.asarray([point["source_xy"] for point in points], dtype=np.float64)
                target_points = np.asarray([point["rectified_xy"] for point in points], dtype=np.float64)
                image_h, image_w = gray.shape[:2]
                output_w, output_h = sample["output_size"]
                if (np.any(source_points[:, 0] < 0) or np.any(source_points[:, 0] >= image_w)
                        or np.any(source_points[:, 1] < 0) or np.any(source_points[:, 1] >= image_h)
                        or np.any(target_points[:, 0] < 0) or np.any(target_points[:, 0] >= output_w)
                        or np.any(target_points[:, 1] < 0) or np.any(target_points[:, 1] >= output_h)):
                    raise ReferenceValidationError(
                        f"{sample['sample_id']}: independent control points must lie within "
                        "the source and rectified image bounds"
                    )
                contour = np.asarray(boundary["corners"], dtype=np.float32)
                minimum_interior_distance = max(5.0, 0.01 * min(image_w, image_h))
                for source_point in source_points:
                    distance = cv2.pointPolygonTest(
                        contour, (float(source_point[0]), float(source_point[1])), True
                    )
                    if distance < minimum_interior_distance:
                        raise ReferenceValidationError(
                            f"{sample['sample_id']}: control point is not an independent "
                            "interior landmark (too close to/outside the fitted boundary)"
                        )
                try:
                    rectified = rectify(gray, boundary["corners"], tuple(sample["output_size"]))
                except GeometryError as exc:
                    row = {
                        "sample_id": sample["sample_id"],
                        "kind": "module",
                        "accepted": False,
                        "reason": f"homography rectification failed: {exc}",
                    }
                    geometry_rows.append(row)
                    sample_rows.append(row)
                    continue
                independent = validate_homography_points(
                    rectified["homography"]["matrix"], source_points, target_points
                )
                grid = detect_cell_grid(
                    rectified["image"],
                    expected_rows=sample["expected_rows"],
                    expected_cols=sample["expected_cols"],
                    min_cell_size_px=sample["min_cell_size_px"],
                )
                max_error = float(independent["max_error_px"])
                row = {
                    "sample_id": sample["sample_id"],
                    "kind": "module",
                    "accepted": max_error <= float(acceptance["max_geometry_error_px"]),
                    "boundary_found": True,
                    "boundary_area_fraction": round(float(boundary["area_fraction"]), 6),
                    "independent_control_points": independent,
                    "grid": {
                        "found": bool(grid["found"]),
                        "rows": grid.get("rows"),
                        "cols": grid.get("cols"),
                        "checks": grid.get("checks"),
                        "reason_codes": grid.get("reason_codes", []),
                    },
                    "geometry_tolerance_px": float(acceptance["max_geometry_error_px"]),
                }
                if not grid["found"]:
                    row["accepted"] = False
                    row["grid_failure"] = "expected cell grid was not accepted"
            geometry_rows.append(row)
            sample_rows.append(row)

    required = set(manifest.get("required_kinds", ["cell", "module"]))
    cell_metrics: dict[str, Any] = {}
    if "cell" in required:
        cell_metrics = {
            "sample_count": len(cell_rows),
            "busbars": _aggregate_counts(cell_rows, "busbars"),
            "fingers": _aggregate_counts(cell_rows, "fingers"),
            "busbar_exact_count_accuracy": round(
                sum(row["busbar_count_predicted"] == row["busbar_count_reference"] for row in cell_rows)
                / len(cell_rows), 6
            ) if cell_rows else 0.0,
        }

    geometry_pass_rate = (
        sum(row["accepted"] for row in geometry_rows) / len(geometry_rows)
        if geometry_rows else None
    )
    geometry_errors = [
        float(row["independent_control_points"]["max_error_px"])
        for row in geometry_rows if "independent_control_points" in row
    ]
    geometry_metrics = {
        "sample_count": len(geometry_rows),
        "accepted_count": sum(bool(row["accepted"]) for row in geometry_rows),
        "pass_rate": round(float(geometry_pass_rate), 6) if geometry_pass_rate is not None else None,
        "max_control_point_error_px": round(max(geometry_errors), 6) if geometry_errors else None,
        "mean_control_point_error_px": round(float(np.mean(geometry_errors)), 6) if geometry_errors else None,
    }

    failures = []
    if "cell" in required:
        if cell_metrics["busbars"]["f1"] < float(acceptance["min_busbar_f1"]):
            failures.append("busbar F1 below required minimum")
        if cell_metrics["fingers"]["f1"] < float(acceptance["min_finger_f1"]):
            failures.append("finger F1 below required minimum")
    if "module" in required:
        if geometry_pass_rate is None or geometry_pass_rate < float(acceptance["min_geometry_pass_rate"]):
            failures.append("real-module geometry pass rate below required minimum")
        if not geometry_errors or max(geometry_errors) > float(acceptance["max_geometry_error_px"]):
            failures.append("independent control-point error exceeds tolerance or is unavailable")

    return {
        "schema_version": "wameed.imaging-reference-validation-report.v1",
        "status": "accepted" if not failures else "rejected",
        "accepted": not failures,
        "evidence_class": manifest["evidence_class"],
        "reference_set_id": manifest["reference_set_id"],
        "camera_profile_id": manifest["camera_profile_id"],
        "manifest_sha256": loaded["manifest_sha256"],
        "sample_count": len(sample_rows),
        "cell_metrics": cell_metrics,
        "geometry_metrics": geometry_metrics,
        "acceptance_criteria": acceptance,
        "acceptance_failures": failures,
        "samples": sample_rows,
        "limitations": [
            "Metallization results are box-level observations, not electrical connectivity or defect diagnosis.",
            "Grid acceptance depends on visible inter-cell gaps; flush-cell layouts require a separate segmentation path.",
            "Geometry error is measured against independent annotated internal control points, not the corner-fitting residual.",
        ],
    }
