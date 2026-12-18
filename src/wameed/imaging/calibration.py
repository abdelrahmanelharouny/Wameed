"""Reference-capture quality calibration (Phase 4.3).

Calibration is deliberately evidence-gated:
- labels are human-adjudicated and tied to a camera/capture profile;
- capture groups are disjoint between calibration and validation partitions;
- every source image is path-contained and SHA-256 verified;
- thresholds are fitted on calibration samples only and evaluated once on
  the held-out validation partition;
- a profile is executable only when its validation acceptance gates pass.

The module never turns synthetic fixtures or dataset-level severity labels into
camera-calibration evidence. The manifest contract is documented in
docs/imaging/phase4.3_reference_capture_manifest.md.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from pathlib import Path
from typing import Any

import numpy as np

from .io import convert_to_grayscale, load_image
from .quality import DEFAULT_THRESHOLDS, assess_quality, compute_quality_metrics

CALIBRATION_SCHEMA_VERSION = "wameed.quality-calibration.v1"
REFERENCE_SCHEMA_VERSION = "wameed.quality-reference-captures.v1"
ALLOWED_ISSUE_TAGS = {
    "saturated",
    "underexposed",
    "blurred",
    "soft_focus",
    "ambient_contamination",
}
RETAKE_TAGS = {"saturated", "underexposed", "blurred"}
WARN_TAGS = {"soft_focus", "ambient_contamination"}
THRESHOLD_SPECS = (
    ("saturation_ratio", "saturated", "saturation_max_ratio", "high"),
    ("underexposure_ratio", "underexposed", "underexposure_max_ratio", "high"),
    ("blur_score_laplacian_var", "blurred", "blur_min_score", "low"),
    ("blur_score_laplacian_var", "blur", "blur_warn_score", "low"),
    ("ambient_border_ring_mean", "ambient_contamination", "ambient_border_max_mean", "high"),
)


class CalibrationError(ValueError):
    """Invalid reference-set evidence or an unusable calibration profile."""


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_verdict(tags: set[str]) -> str:
    if tags & RETAKE_TAGS:
        return "RETAKE"
    if tags & WARN_TAGS:
        return "WARN"
    return "PASS"


def load_reference_capture_manifest(
    manifest_path: str | Path,
    *,
    verify_hashes: bool = True,
) -> dict[str, Any]:
    """Load and strictly validate an adjudicated camera reference manifest."""
    path = Path(manifest_path).expanduser().resolve()
    if not path.is_file():
        raise CalibrationError(f"reference manifest does not exist: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CalibrationError(f"cannot read reference manifest: {exc}") from exc
    if not isinstance(payload, dict):
        raise CalibrationError("reference manifest root must be a JSON object")
    if payload.get("schema_version") != REFERENCE_SCHEMA_VERSION:
        raise CalibrationError(
            f"schema_version must be {REFERENCE_SCHEMA_VERSION!r}"
        )
    evidence_class = payload.get("evidence_class")
    if not isinstance(evidence_class, str) or evidence_class not in {"real_camera_reference", "synthetic_test_fixture"}:
        raise CalibrationError(
            "evidence_class must be real_camera_reference or synthetic_test_fixture"
        )
    if evidence_class == "synthetic_test_fixture" and payload.get("test_only") is not True:
        raise CalibrationError("synthetic_test_fixture manifests must declare test_only=true")
    for field in ("reference_set_id", "capture_protocol_version"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            raise CalibrationError(f"manifest field {field!r} must be a non-empty string")

    profile = payload.get("camera_profile")
    required_profile = (
        "profile_id", "camera_model", "sensor_bit_depth", "pixel_format",
        "exposure_us", "gain_db", "black_level", "white_level",
        "lens_model", "working_distance_mm", "capture_mode",
    )
    if not isinstance(profile, dict):
        raise CalibrationError("camera_profile must be an object")
    for field in required_profile:
        if field not in profile or profile[field] is None or profile[field] == "":
            raise CalibrationError(f"camera_profile.{field} is required")
    for field in ("profile_id", "camera_model", "pixel_format", "lens_model", "capture_mode"):
        if not isinstance(profile[field], str) or not profile[field].strip():
            raise CalibrationError(f"camera_profile.{field} must be a non-empty string")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}", str(profile["profile_id"])):
        raise CalibrationError("camera_profile.profile_id must be a safe 2-64 character identifier")
    if (isinstance(profile["sensor_bit_depth"], bool)
            or not isinstance(profile["sensor_bit_depth"], int)
            or profile["sensor_bit_depth"] not in (8, 10, 12, 14, 16)):
        raise CalibrationError("camera_profile.sensor_bit_depth must be 8, 10, 12, 14, or 16")
    for field in ("exposure_us", "working_distance_mm"):
        value = profile[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise CalibrationError(f"camera_profile.{field} must be finite and positive")
    for field in ("gain_db", "black_level", "white_level"):
        value = profile[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise CalibrationError(f"camera_profile.{field} must be finite")
    sensor_max = (1 << int(profile["sensor_bit_depth"])) - 1
    if not (0 <= profile["black_level"] < profile["white_level"] <= sensor_max):
        raise CalibrationError(
            "camera_profile black_level/white_level must satisfy "
            f"0 <= black_level < white_level <= {sensor_max} for the declared sensor bit depth"
        )
    if not isinstance(profile["capture_mode"], str) or not profile["capture_mode"].strip():
        raise CalibrationError("camera_profile.capture_mode must be a non-empty string")

    samples = payload.get("samples")
    if not isinstance(samples, list) or not samples:
        raise CalibrationError("samples must be a non-empty list")
    root = path.parent.resolve()
    sample_ids: set[str] = set()
    image_hashes: set[str] = set()
    groups_by_split: dict[str, set[str]] = {"calibration": set(), "validation": set()}
    validated_samples: list[dict[str, Any]] = []
    for index, raw in enumerate(samples):
        if not isinstance(raw, dict):
            raise CalibrationError(f"samples[{index}] must be an object")
        sample = dict(raw)
        sample_id = sample.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id.strip() or sample_id in sample_ids:
            raise CalibrationError(f"samples[{index}].sample_id must be unique and non-empty")
        sample_ids.add(sample_id)
        split = sample.get("split")
        if not isinstance(split, str) or split not in groups_by_split:
            raise CalibrationError(f"samples[{index}].split must be calibration or validation")
        group_id = sample.get("capture_group_id")
        if not isinstance(group_id, str) or not group_id.strip():
            raise CalibrationError(f"samples[{index}].capture_group_id is required")
        groups_by_split[split].add(group_id)
        image_path = sample.get("image_path")
        if not isinstance(image_path, str) or not image_path.strip() or Path(image_path).is_absolute():
            raise CalibrationError(f"samples[{index}].image_path must be a relative path")
        resolved = (root / image_path).resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise CalibrationError(f"samples[{index}].image_path escapes manifest directory") from exc
        if not resolved.is_file():
            raise CalibrationError(f"samples[{index}] image does not exist: {image_path}")
        expected_hash = sample.get("sha256")
        if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise CalibrationError(f"samples[{index}].sha256 must be a lowercase SHA-256 digest")
        if expected_hash in image_hashes:
            raise CalibrationError(f"duplicate image SHA-256 in reference set: {expected_hash}")
        image_hashes.add(expected_hash)
        if verify_hashes:
            actual_hash = sha256_file(resolved)
            if actual_hash != expected_hash:
                raise CalibrationError(f"SHA-256 mismatch for sample {sample_id}")
        tags = sample.get("issue_tags")
        if not isinstance(tags, list) or any(
            not isinstance(tag, str) or tag not in ALLOWED_ISSUE_TAGS for tag in tags
        ):
            raise CalibrationError(
                f"samples[{index}].issue_tags must contain only {sorted(ALLOWED_ISSUE_TAGS)}"
            )
        if len(set(tags)) != len(tags):
            raise CalibrationError(f"samples[{index}].issue_tags contains duplicates")
        expected = sample.get("expected_verdict")
        if not isinstance(expected, str) or expected not in {"PASS", "WARN", "RETAKE"} or expected != _expected_verdict(set(tags)):
            raise CalibrationError(
                f"samples[{index}].expected_verdict conflicts with its adjudicated issue_tags"
            )
        adjudication = sample.get("adjudication")
        if not isinstance(adjudication, dict) or adjudication.get("status") != "adjudicated":
            raise CalibrationError(f"samples[{index}] must have adjudication.status='adjudicated'")
        for field in ("reviewer_id", "reviewed_at"):
            if not isinstance(adjudication.get(field), str) or not adjudication[field].strip():
                raise CalibrationError(f"samples[{index}].adjudication.{field} is required")
        sample["_resolved_image_path"] = resolved
        validated_samples.append(sample)

    overlap = groups_by_split["calibration"] & groups_by_split["validation"]
    if overlap:
        raise CalibrationError(
            "capture-group leakage: groups appear in both calibration and validation: "
            + ", ".join(sorted(overlap))
        )
    for split in groups_by_split:
        partition = [sample for sample in validated_samples if sample["split"] == split]
        if not partition:
            raise CalibrationError(f"reference set has no {split} samples")
        # Every fitted issue needs positive and negative evidence across
        # multiple capture groups, not just many correlated frames.
        for _, label_name, threshold_key, _ in THRESHOLD_SPECS:
            positive_groups = {
                sample["capture_group_id"] for sample in partition
                if _issue_label({"issue_tags": set(sample["issue_tags"])}, label_name)
            }
            negative_groups = {
                sample["capture_group_id"] for sample in partition
                if not _issue_label({"issue_tags": set(sample["issue_tags"])}, label_name)
            }
            if len(positive_groups) < 3 or len(negative_groups) < 3:
                raise CalibrationError(
                    f"{threshold_key}: {split} positive and negative labels must each span "
                    "at least three capture groups"
                )
    return {
        "manifest": payload,
        "manifest_path": path,
        "manifest_sha256": sha256_file(path),
        "root": root,
        "samples": validated_samples,
    }


def collect_reference_metrics(loaded_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Load each verified source image and compute metrics on canonical gray."""
    records = []
    for sample in loaded_manifest["samples"]:
        image = load_image(sample["_resolved_image_path"], image_id=sample["sample_id"])
        gray, conversion = convert_to_grayscale(image.image)
        metrics = compute_quality_metrics(gray)
        records.append({
            "sample_id": sample["sample_id"],
            "split": sample["split"],
            "capture_group_id": sample["capture_group_id"],
            "issue_tags": set(sample["issue_tags"]),
            "expected_verdict": sample["expected_verdict"],
            "sha256": sample["sha256"],
            "metrics": metrics,
            "conversion": conversion,
            "gray": gray,
        })
    return records


def _binary_metrics(values: np.ndarray, labels: np.ndarray, threshold: float, direction: str) -> dict[str, Any]:
    predicted = values > threshold if direction == "high" else values < threshold
    positives = int(labels.sum())
    negatives = int((~labels).sum())
    tp = int(np.logical_and(predicted, labels).sum())
    fp = int(np.logical_and(predicted, ~labels).sum())
    fn = int(np.logical_and(~predicted, labels).sum())
    tn = int(np.logical_and(~predicted, ~labels).sum())
    sensitivity = tp / positives if positives else 0.0
    specificity = tn / negatives if negatives else 0.0
    return {
        "samples": int(len(labels)),
        "positive_samples": positives,
        "negative_samples": negatives,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "sensitivity": round(sensitivity, 6),
        "specificity": round(specificity, 6),
        "balanced_accuracy": round((sensitivity + specificity) / 2.0, 6),
    }


def _fit_operating_threshold(
    values: list[float],
    labels: list[bool],
    direction: str,
    target_sensitivity: float,
) -> tuple[float, dict[str, Any]]:
    x = np.asarray(values, dtype=np.float64)
    y = np.asarray(labels, dtype=bool)
    unique = np.unique(x)
    if not np.all(np.isfinite(x)) or len(unique) < 2:
        raise CalibrationError("threshold fitting requires finite values with at least two distinct values")
    if direction not in {"high", "low"}:
        raise CalibrationError(f"unsupported threshold direction: {direction}")
    eps = max(float(unique[-1] - unique[0]) * 1e-9, 1e-9)
    candidates = [float(unique[0] - eps)]
    candidates.extend(float((a + b) / 2.0) for a, b in zip(unique[:-1], unique[1:]))
    candidates.append(float(unique[-1] + eps))
    scored = [(candidate, _binary_metrics(x, y, candidate, direction)) for candidate in candidates]
    feasible = [(t, m) for t, m in scored if m["sensitivity"] + 1e-12 >= target_sensitivity]
    if feasible:
        if direction == "high":
            threshold, metrics = max(feasible, key=lambda item: (item[1]["specificity"], item[0]))
        else:
            threshold, metrics = max(feasible, key=lambda item: (item[1]["specificity"], -item[0]))
        target_met = True
        selection = "maximum_specificity_at_target_sensitivity"
    else:
        threshold, metrics = max(
            scored,
            key=lambda item: (
                item[1]["balanced_accuracy"],
                item[1]["sensitivity"],
                item[0] if direction == "high" else -item[0],
            ),
        )
        target_met = False
        selection = "best_balanced_accuracy_target_sensitivity_unmet"
    return threshold, {**metrics, "target_sensitivity": target_sensitivity,
                       "target_met": target_met, "selection": selection}


def _issue_label(record: dict[str, Any], label_name: str) -> bool:
    tags = record["issue_tags"]
    if label_name == "blur":
        return bool(tags & {"blurred", "soft_focus"})
    return label_name in tags


def calibrate_quality_thresholds(
    manifest_path: str | Path,
    *,
    target_sensitivity: float = 0.90,
    min_class_samples: int = 5,
    min_validation_class_samples: int = 3,
    min_verdict_accuracy: float = 0.80,
) -> dict[str, Any]:
    """Fit quality thresholds on calibration groups and evaluate on held-out groups.

    The result is only marked accepted when all per-issue validation
    sensitivities and the overall adjudicated-verdict accuracy meet policy.
    No image or local absolute path is copied into the profile.
    """
    if isinstance(target_sensitivity, bool) or not isinstance(target_sensitivity, (int, float)) or not math.isfinite(target_sensitivity) or not 0.5 < target_sensitivity <= 1.0:
        raise CalibrationError("target_sensitivity must be finite and in (0.5, 1.0]")
    if (isinstance(min_class_samples, bool) or not isinstance(min_class_samples, int)
            or min_class_samples < 5):
        raise CalibrationError("min_class_samples must be an integer >= 5")
    if (isinstance(min_validation_class_samples, bool)
            or not isinstance(min_validation_class_samples, int)
            or min_validation_class_samples < 3):
        raise CalibrationError("min_validation_class_samples must be an integer >= 3")
    if (isinstance(min_verdict_accuracy, bool)
            or not isinstance(min_verdict_accuracy, (int, float))
            or not math.isfinite(min_verdict_accuracy)
            or not 0.5 <= min_verdict_accuracy <= 1.0):
        raise CalibrationError("min_verdict_accuracy must be finite and in [0.5, 1.0]")

    loaded = load_reference_capture_manifest(manifest_path)
    records = collect_reference_metrics(loaded)
    train = [r for r in records if r["split"] == "calibration"]
    validation = [r for r in records if r["split"] == "validation"]
    thresholds = dict(DEFAULT_THRESHOLDS)
    fit_results: dict[str, Any] = {}
    validation_results: dict[str, Any] = {}
    acceptance_reasons: list[str] = []

    for metric_name, label_name, threshold_key, direction in THRESHOLD_SPECS:
        fit_labels = [_issue_label(row, label_name) for row in train]
        val_labels = [_issue_label(row, label_name) for row in validation]
        fit_values = [float(row["metrics"][metric_name]) for row in train]
        val_values = [float(row["metrics"][metric_name]) for row in validation]
        fit_pos, fit_neg = sum(fit_labels), len(fit_labels) - sum(fit_labels)
        val_pos, val_neg = sum(val_labels), len(val_labels) - sum(val_labels)
        if fit_pos < min_class_samples or fit_neg < min_class_samples:
            raise CalibrationError(
                f"{threshold_key}: calibration partition needs at least {min_class_samples} "
                f"positive and negative samples (got {fit_pos}/{fit_neg})"
            )
        if val_pos < min_validation_class_samples or val_neg < min_validation_class_samples:
            raise CalibrationError(
                f"{threshold_key}: validation partition needs at least "
                f"{min_validation_class_samples} positive and negative samples "
                f"(got {val_pos}/{val_neg})"
            )

        threshold, fit_metrics = _fit_operating_threshold(
            fit_values, fit_labels, direction, target_sensitivity
        )
        validation_metrics = _binary_metrics(
            np.asarray(val_values, dtype=np.float64),
            np.asarray(val_labels, dtype=bool),
            threshold,
            direction,
        )
        validation_metrics["target_sensitivity"] = target_sensitivity
        validation_metrics["target_met"] = (
            validation_metrics["sensitivity"] + 1e-12 >= target_sensitivity
        )
        if not fit_metrics["target_met"]:
            acceptance_reasons.append(f"{threshold_key}: calibration sensitivity target not met")
        if not validation_metrics["target_met"]:
            acceptance_reasons.append(f"{threshold_key}: held-out validation sensitivity below target")
        thresholds[threshold_key] = round(float(threshold), 6)
        fit_results[threshold_key] = {
            "metric": metric_name,
            "label": label_name,
            "direction": direction,
            "threshold": thresholds[threshold_key],
            **fit_metrics,
        }
        validation_results[threshold_key] = validation_metrics

    if thresholds["blur_warn_score"] <= thresholds["blur_min_score"]:
        acceptance_reasons.append(
            "blur_warn_score must be greater than blur_min_score; annotated focus tiers are not separable"
        )

    verdict_rows = []
    for row in validation:
        quality = assess_quality(
            row["gray"],
            thresholds=thresholds,
            threshold_source="phase4.3_validation",
        )
        verdict_rows.append({
            "sample_id": row["sample_id"],
            "expected": row["expected_verdict"],
            "predicted": quality.status,
            "correct": quality.status == row["expected_verdict"],
            "reasons": quality.reasons,
        })
    verdict_accuracy = sum(item["correct"] for item in verdict_rows) / len(verdict_rows)
    if verdict_accuracy + 1e-12 < min_verdict_accuracy:
        acceptance_reasons.append(
            f"overall held-out verdict accuracy {verdict_accuracy:.3f} "
            f"is below required {min_verdict_accuracy:.3f}"
        )

    manifest = loaded["manifest"]
    profile_id = str(manifest["camera_profile"]["profile_id"])
    threshold_source = (
        f"camera_calibration:{profile_id}:manifest_sha256:{loaded['manifest_sha256'][:16]}"
    )
    evidence_class = manifest["evidence_class"]
    if evidence_class != "real_camera_reference":
        acceptance_reasons.append(
            "synthetic test fixtures can exercise calibration code but cannot authorize a camera profile"
        )
    accepted = not acceptance_reasons
    return {
        "schema_version": CALIBRATION_SCHEMA_VERSION,
        "status": "accepted" if accepted else "rejected",
        "accepted": accepted,
        "evidence_class": evidence_class,
        "profile_id": profile_id,
        "camera_profile_id": profile_id,
        "reference_set_id": manifest["reference_set_id"],
        "capture_protocol_version": manifest["capture_protocol_version"],
        "manifest_sha256": loaded["manifest_sha256"],
        "threshold_source": threshold_source,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "camera_profile": {
            key: value for key, value in manifest["camera_profile"].items()
            if key != "serial_number"
        },
        "thresholds": thresholds,
        "fit": {
            "partition": "calibration",
            "sample_count": len(train),
            "capture_group_count": len({row["capture_group_id"] for row in train}),
            "target_sensitivity": target_sensitivity,
            "minimum_class_samples": min_class_samples,
            "operating_points": fit_results,
        },
        "validation": {
            "partition": "validation",
            "sample_count": len(validation),
            "capture_group_count": len({row["capture_group_id"] for row in validation}),
            "minimum_class_samples": min_validation_class_samples,
            "minimum_verdict_accuracy": min_verdict_accuracy,
            "verdict_accuracy": round(float(verdict_accuracy), 6),
            "verdicts": verdict_rows,
            "issue_metrics": validation_results,
        },
        "acceptance_reasons": acceptance_reasons,
        "limitations": [
            "Thresholds are camera-profile and capture-protocol specific; do not reuse across profiles.",
            "Blur and SNR remain image-content dependent proxies, not physical focus or sensor-noise measurements.",
            "Ambient-border evidence is valid only when the acquisition protocol guarantees a dark border around the module.",
            "This calibration applies only to the adjudicated reference-capture population and the recorded intensity-conversion policy.",
        ],
    }


def load_calibration_profile(profile_path: str | Path) -> dict[str, Any]:
    """Load an accepted profile; reject stale, malformed, or failed profiles."""
    path = Path(profile_path).expanduser()
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CalibrationError(f"cannot read calibration profile {path}: {exc}") from exc
    if not isinstance(profile, dict):
        raise CalibrationError("calibration profile root must be a JSON object")
    if profile.get("schema_version") != CALIBRATION_SCHEMA_VERSION:
        raise CalibrationError(f"unsupported calibration profile schema in {path}")
    if profile.get("evidence_class") != "real_camera_reference":
        raise CalibrationError("synthetic or non-camera evidence cannot authorize a production profile")
    if profile.get("accepted") is not True or profile.get("status") != "accepted":
        raise CalibrationError("calibration profile has not passed its held-out acceptance gates")
    if not isinstance(profile.get("camera_profile_id"), str) or not profile["camera_profile_id"]:
        raise CalibrationError("calibration profile has no camera_profile_id")
    if not isinstance(profile.get("manifest_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", profile["manifest_sha256"]
    ):
        raise CalibrationError("calibration profile has invalid manifest_sha256")
    thresholds = profile.get("thresholds")
    if not isinstance(thresholds, dict):
        raise CalibrationError("calibration profile thresholds must be an object")
    required = set(DEFAULT_THRESHOLDS)
    if not required.issubset(thresholds):
        raise CalibrationError(f"calibration profile is missing thresholds: {sorted(required - set(thresholds))}")
    for key in required:
        value = thresholds[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise CalibrationError(f"calibration profile threshold {key!r} must be finite numeric")
    if not 0 <= thresholds["saturation_max_ratio"] <= 1:
        raise CalibrationError("saturation_max_ratio must be in [0, 1]")
    if not 0 <= thresholds["underexposure_max_ratio"] <= 1:
        raise CalibrationError("underexposure_max_ratio must be in [0, 1]")
    for key in ("saturation_threshold", "underexposure_threshold", "usable_low", "usable_high"):
        if not 0 <= thresholds[key] <= 255:
            raise CalibrationError(f"{key} must be in canonical uint8 range [0, 255]")
    if thresholds["usable_low"] >= thresholds["usable_high"]:
        raise CalibrationError("usable_low must be below usable_high")
    if thresholds["blur_min_score"] < 0 or thresholds["blur_warn_score"] <= thresholds["blur_min_score"]:
        raise CalibrationError("blur thresholds must be non-negative and warn must exceed retake")
    if not 0 <= thresholds["ambient_border_max_mean"] <= 255:
        raise CalibrationError("ambient_border_max_mean must be in [0, 255]")
    if not 0 < thresholds["border_ring_fraction"] <= 0.5:
        raise CalibrationError("border_ring_fraction must be in (0, 0.5]")
    if not isinstance(profile.get("threshold_source"), str) or not profile["threshold_source"].strip():
        raise CalibrationError("calibration profile has no threshold_source")
    return profile


def write_calibration_profile(profile: dict[str, Any], output_path: str | Path) -> Path:
    """Write a strict JSON calibration profile atomically."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(
        json.dumps(profile, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)
    return destination
