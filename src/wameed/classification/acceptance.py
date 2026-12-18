"""Phase 5.1 checks for real ELPV experiment evidence packages."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

EXPECTED_MODELS = ("hog_svm", "resnet18")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_phase5_artifacts(
    output_dir: str | Path,
    *,
    split_manifest: str | Path | None = None,
) -> dict:
    root = Path(output_dir).resolve()
    errors: list[str] = []
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})
        if not passed:
            errors.append(f"{name}: {detail}")

    record_path = root / "experiment_record.json"
    comparison_path = root / "comparison.json"
    if not record_path.is_file() or not comparison_path.is_file():
        check("experiment_files", False, "experiment_record.json and comparison.json are required")
        payload = {
            "schema_version": "wameed.phase5.1-acceptance.v1",
            "status": "BLOCKED",
            "scientific_acceptance": "PENDING_REAL_DATA_AND_DOMAIN_REVIEW",
            "checks": checks,
            "errors": errors,
        }
        root.mkdir(parents=True, exist_ok=True)
        (root / "phase5.1_acceptance.json").write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return payload

    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
        comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    except Exception as exc:
        check("json_parse", False, str(exc))
        record, comparison = {}, {}

    evaluation = record.get("evaluation", {})
    dataset = record.get("dataset", {})
    check(
        "dataset_identity",
        dataset.get("dataset_id") == "elpv" and int(dataset.get("n_samples", 0)) == 2624,
        "The experiment must identify the audited 2,624-image ELPV corpus.",
    )
    check(
        "split_integrity",
        dataset.get("exact_image_hashes_verified") is True
        and dataset.get("split_validation_errors") == []
        and bool(dataset.get("split_manifest_sha256")),
        "The run must record exact-image hashing, zero split errors, and the pinned split SHA-256.",
    )
    check(
        "test_firewall",
        evaluation.get("test_not_used_for_selection") is True
        and "single held-out" in str(evaluation.get("test_role", "")).lower(),
        "Test must be documented as a one-time held-out evaluation, never model selection/calibration.",
    )
    check(
        "validation_only_calibration",
        "validation" in str(evaluation.get("validation_role", "")).lower(),
        "Model selection, temperature scaling, and reject-threshold selection must use validation only.",
    )

    expected_test_ids: set[str] | None = None
    if split_manifest is None:
        check(
            "local_split_manifest",
            False,
            "A path to the full local split manifest is required for acceptance.",
        )
    else:
        manifest_path = Path(split_manifest).resolve()
        expected_hash = dataset.get("split_manifest_sha256")
        actual_hash = _sha256(manifest_path) if manifest_path.is_file() else None
        check(
            "local_split_manifest",
            actual_hash is not None and actual_hash == expected_hash,
            f"Local full split manifest SHA-256 must match the experiment record; expected={expected_hash}, actual={actual_hash}.",
        )
        if actual_hash is not None and actual_hash == expected_hash:
            try:
                split_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                expected_test_ids = set(split_payload["split_sample_ids"]["test"])
                check(
                    "pinned_test_population",
                    bool(expected_test_ids),
                    "The pinned split manifest must contain a non-empty test partition.",
                )
            except Exception as exc:
                check("pinned_test_population", False, f"Could not read the test partition: {exc}")

    model_rows = {item.get("model"): item for item in record.get("models", [])}
    check(
        "both_models_present",
        set(model_rows) == set(EXPECTED_MODELS),
        "Both HOG+SVM and grayscale ResNet-18 runs are required for the Phase 5.1 comparison.",
    )
    comparison_models = {item.get("model") for item in comparison.get("models", [])}
    check(
        "comparison_consistency",
        comparison_models == set(EXPECTED_MODELS)
        and comparison.get("test_metrics_are_not_used_for_model_selection") is True
        and comparison.get("preferred_model_by_validation_only") in EXPECTED_MODELS,
        "The comparison must include both baselines and rank by validation metrics only.",
    )

    test_counts = []
    test_sample_sets: dict[str, set[str]] = {}
    for model_name in EXPECTED_MODELS:
        row = model_rows.get(model_name)
        if not row:
            continue
        model_dir = root / model_name
        evaluation_path = model_dir / "evaluation.json"
        card_path = model_dir / "MODEL_CARD.md"
        errors_path = model_dir / "error_analysis.json"
        predictions_path = model_dir / "test_predictions.csv"
        required = all(path.is_file() for path in (evaluation_path, card_path, errors_path, predictions_path))
        check(
            f"{model_name}_artifacts",
            required,
            "evaluation.json, MODEL_CARD.md, error_analysis.json and test_predictions.csv are required.",
        )
        if not required:
            continue
        try:
            metrics = json.loads(evaluation_path.read_text(encoding="utf-8"))
            test = metrics["test"]
            n_test = int(test["n_samples"])
            per_class = test["per_class"]
            class_support = [int(per_class[name]["support"]) for name in ("0.00", "0.33", "0.67", "1.00")]
            with predictions_path.open("r", encoding="utf-8", newline="") as stream:
                prediction_rows = list(csv.DictReader(stream))
            prediction_ids = {item["sample_id"] for item in prediction_rows}
            predictions_valid = (
                len(prediction_rows) == n_test
                and len(prediction_ids) == n_test
                and all(item["split"] == "test" for item in prediction_rows)
                and expected_test_ids is not None
                and prediction_ids == expected_test_ids
            )
            test_sample_sets[model_name] = prediction_ids
            finite_metrics = all(
                math.isfinite(float(test[key]))
                for key in ("accuracy", "balanced_accuracy", "macro_f1", "ordinal_severity_mae",
                            "ordinal_severity_rmse", "ece_15_bins", "multiclass_brier_score")
            )
        except Exception as exc:
            check(f"{model_name}_metric_schema", False, f"Could not validate evaluation output: {exc}")
            continue
        check(
            f"{model_name}_all_levels",
            len(class_support) == 4 and all(value > 0 for value in class_support),
            f"All four held-out severity levels must have support; found={class_support}.",
        )
        check(
            f"{model_name}_test_predictions",
            predictions_valid,
            f"Expected {n_test} unique prediction rows with split=test.",
        )
        check(f"{model_name}_finite_metrics", finite_metrics, "Core test metrics must be finite.")
        test_counts.append(n_test)

        artifact = Path(str(row.get("artifact_path", "")))
        artifact_exists = artifact.is_file()
        artifact_hash_ok = artifact_exists and _sha256(artifact) == row.get("artifact_sha256")
        check(
            f"{model_name}_checkpoint_integrity",
            artifact_hash_ok,
            "The model checkpoint must exist and match the SHA-256 recorded in experiment_record.json.",
        )
        check(
            f"{model_name}_validation_selection",
            isinstance(row.get("validation_macro_f1"), (int, float))
            and math.isfinite(float(row.get("validation_macro_f1")))
            and "validation" in str(metrics.get("test", {}).get("calibration", {}).get("threshold_source", "")).lower(),
            "Validation metrics and validation-derived uncertainty calibration provenance are required.",
        )

    check(
        "same_test_population",
        len(test_counts) == 2
        and len(set(test_counts)) == 1
        and test_counts[0] > 0
        and test_sample_sets.get("hog_svm") == test_sample_sets.get("resnet18"),
        f"Both models must be evaluated on the exact same non-empty held-out test IDs; counts={test_counts}.",
    )
    payload = {
        "schema_version": "wameed.phase5.1-acceptance.v1",
        "status": "READY_FOR_DOMAIN_REVIEW" if not errors else "BLOCKED",
        "scientific_acceptance": "PENDING_DOMAIN_OWNER_REVIEW",
        "automatic_threshold_verdict": "NOT_DEFINED",
        "checks": checks,
        "errors": errors,
        "interpretation": (
            "A complete real-data evidence package is not equivalent to scientific approval. "
            "A domain owner must review class-wise results, calibration, failures and Model Cards."
        ),
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "phase5.1_acceptance.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return payload
