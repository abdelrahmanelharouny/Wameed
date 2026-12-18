"""Run the consolidated Wameed software workflow after local-data preflight."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
sys.path.insert(0, str(SRC))

from wameed.common import write_json  # noqa: E402
from wameed.data.readiness import check_dataset_readiness  # noqa: E402
from wameed.geometry.metrics import geometry_metrics  # noqa: E402

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


class RunStepError(RuntimeError):
    """Raised when a required run step fails."""


def _run_step(name: str, command: list[str], run_dir: Path, records: list[dict]) -> None:
    log_dir = run_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    environment = {
        **os.environ,
        "PYTHONPATH": str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }
    completed = subprocess.run(
        command, cwd=REPO, env=environment, capture_output=True, text=True, check=False
    )
    log_path = log_dir / f"{name}.log"
    log_path.write_text(
        "COMMAND: " + " ".join(command)
        + "\n\nSTDOUT:\n" + completed.stdout
        + "\nSTDERR:\n" + completed.stderr,
        encoding="utf-8",
    )
    records.append({
        "step": name,
        "status": "COMPLETE" if completed.returncode == 0 else "FAILED",
        "return_code": completed.returncode,
        "command": command,
        "log": str(log_path.relative_to(run_dir)),
    })
    if completed.returncode:
        raise RunStepError(
            f"{name} failed with exit code {completed.returncode}; see {log_path}"
        )


def _phase8_summary(phase7_root: Path, output_path: Path) -> dict:
    comparison_path = phase7_root / "comparison.json"
    selected_model = "unet"
    if comparison_path.is_file():
        comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
        model_records = comparison.get("models", {})
        eligible = [
            (name, record) for name, record in model_records.items()
            if record.get("validation", {}).get("macro_image_dice") is not None
        ]
        if not eligible:
            raise RunStepError("Phase 7 model comparison has no validation score for selection")
        selected_model, selected_record = max(
            eligible,
            key=lambda pair: pair[1]["validation"]["macro_image_dice"],
        )
        run_root = Path(selected_record["artifact_directory"]).expanduser().resolve()
    else:
        records = sorted(
            phase7_root.glob("run_*/experiment_record.json"),
            key=lambda path: path.stat().st_mtime,
        )
        if not records:
            raise RunStepError("Phase 7 finished without an experiment_record.json or comparison.json")
        run_root = records[-1].parent
    predictions = json.loads(
        (run_root / "test_predictions.json").read_text(encoding="utf-8")
    )
    results = []
    for item in predictions.get("predictions", []):
        mask_path = (run_root / item["prediction_mask"]).resolve()
        try:
            mask_path.relative_to(run_root.resolve())
        except ValueError as exc:
            raise RunStepError("prediction path escapes Phase 7 artifact directory") from exc
        with Image.open(mask_path) as image:
            mask = np.asarray(image.convert("L"), dtype=np.uint8)
        results.append({"sample_id": item["sample_id"], "metrics": geometry_metrics(mask)})
    areas = [item["metrics"]["defect_area_pixels"] for item in results]
    fractions = [item["metrics"]["defect_area_fraction"] for item in results]
    report = {
        "schema_version": "wameed.phase8-geometry-batch.v1",
        "source_phase7_experiment": str(run_root / "experiment_record.json"),
        "selected_model_by_validation_macro_image_dice": selected_model,
        "sample_count": len(results),
        "physical_calibration_supplied": False,
        "mean_defect_area_pixels": float(np.mean(areas)) if areas else None,
        "median_defect_area_pixels": float(np.median(areas)) if areas else None,
        "mean_defect_area_fraction": float(np.mean(fractions)) if fractions else None,
        "results": results,
        "interpretation_limit": (
            "Measurements describe predicted visual defect masks, not electrically inactive area."
        ),
    }
    write_json(output_path, report, allow_nan=False)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=REPO / "data" / "raw")
    parser.add_argument(
        "--output-root", type=Path, default=REPO / "model_artifacts" / "full_runs"
    )
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--phase5-epochs", type=int)
    parser.add_argument("--phase6-epochs", type=int, default=12)
    parser.add_argument("--phase7-epochs", type=int, default=20)
    parser.add_argument("--skip-phase11-runtime", action="store_true")
    parser.add_argument("--skip-phase4-reference", action="store_true")
    parser.add_argument("--skip-phase9-10-evidence", action="store_true")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()

    readiness = check_dataset_readiness(args.data_root)
    if args.preflight_only:
        print(json.dumps(readiness, indent=2))
        return 0 if readiness["ready_for_training"] else 2
    if not readiness["ready_for_training"]:
        print(json.dumps(readiness, indent=2), file=sys.stderr)
        print("No training started: fix the missing/invalid datasets and rerun preflight.", file=sys.stderr)
        return 2

    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%dT%H%M%S_%fZ")
    run_dir = args.output_root.expanduser().resolve() / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    data_root = args.data_root.expanduser().resolve()
    elpv_root = data_root / "elpv"
    msps_root = data_root / "msps"
    supsi_root = data_root / "supsi" / "PV_EL_HDR_BW_Test_DB"
    annotation_root = data_root.parent / "annotations"
    camera_root = data_root.parent / "local" / "phase4.3" / "camera-a"
    steps: list[dict] = []
    manifest = {
        "schema_version": "wameed.full-run.v1",
        "run_id": run_id,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "RUNNING",
        "data_root": str(data_root),
        "preflight": readiness,
        "steps": steps,
        "scientific_acceptance": "PENDING_DOMAIN_REVIEW",
    }
    write_json(run_dir / "run_manifest.json", manifest, allow_nan=False)

    try:
        _run_step(
            "elpv_audit",
            [sys.executable, str(REPO / "scripts/data_audit/audit_elpv.py"), str(elpv_root)],
            run_dir, steps,
        )
        _run_step(
            "elpv_splits",
            [sys.executable, str(REPO / "scripts/data_audit/make_elpv_splits.py"), str(elpv_root)],
            run_dir, steps,
        )
        _run_step(
            "supsi_audit",
            [sys.executable, str(REPO / "scripts/data_audit/audit_supsi.py"), str(supsi_root)],
            run_dir, steps,
        )
        _run_step(
            "phase10_supsi_descriptive_poc",
            [
                sys.executable, str(REPO / "scripts/analyze_supsi_poc.py"),
                "--dataset-root", str(supsi_root),
                "--output", str(run_dir / "phase10_supsi_poc_report.json"),
            ],
            run_dir, steps,
        )

        phase5_root = run_dir / "phase5_elpv"
        phase5 = [
            sys.executable, str(REPO / "scripts/train_phase5_elpv.py"),
            "--elpv-root", str(elpv_root),
            "--split-manifest", str(REPO / "data/manifests/elpv/split_manifest.json"),
            "--split-summary", str(REPO / "data/manifests/elpv/split_summary.json"),
            "--class-distribution", str(REPO / "data/manifests/elpv/class_distribution.json"),
            "--output-dir", str(phase5_root), "--models", "both", "--device", args.device,
        ]
        if args.phase5_epochs is not None:
            phase5.extend(["--epochs", str(args.phase5_epochs)])
        _run_step("phase5_classification", phase5, run_dir, steps)
        _run_step(
            "phase5_1_acceptance",
            [
                sys.executable, str(REPO / "scripts/validate_phase5_acceptance.py"),
                "--output-dir", str(phase5_root),
                "--split-manifest", str(REPO / "data/manifests/elpv/split_manifest.json"),
            ],
            run_dir, steps,
        )

        phase6_root = run_dir / "phase6_msps"
        _run_step(
            "phase6_detection",
            [
                sys.executable, str(REPO / "scripts/train_phase6_msps.py"),
                "--train-images", str(msps_root / "train/images"),
                "--train-masks", str(msps_root / "train/masks"),
                "--test-images", str(msps_root / "test/images"),
                "--test-masks", str(msps_root / "test/masks"),
                "--output-dir", str(phase6_root),
                "--epochs", str(args.phase6_epochs), "--device", args.device,
            ],
            run_dir, steps,
        )


        detection_root = annotation_root / "detection"
        detection_train_images = detection_root / "train" / "images"
        detection_train_json = detection_root / "train" / "instances.json"
        detection_test_images = detection_root / "test" / "images"
        detection_test_json = detection_root / "test" / "instances.json"
        if detection_train_json.is_file() and detection_test_json.is_file():
            _run_step(
                "phase6_multiclass_detection",
                [
                    sys.executable, str(REPO / "scripts/train_phase6_multiclass_coco.py"),
                    "--train-images", str(detection_train_images),
                    "--train-annotations", str(detection_train_json),
                    "--test-images", str(detection_test_images),
                    "--test-annotations", str(detection_test_json),
                    "--output-dir", str(run_dir / "phase6_multiclass"),
                    "--epochs", str(args.phase6_epochs), "--device", args.device,
                ],
                run_dir, steps,
            )
        else:
            steps.append({
                "step": "phase6_multiclass_detection",
                "status": "SKIPPED_NOT_CONFIGURED",
                "expected_annotation_root": str(detection_root),
                "reason": "human-reviewed class annotations are a separate input; MSPS binary masks do not imply defect subtype",
            })

        phase7_root = run_dir / "phase7_msps"
        _run_step(
            "phase7_model_comparison",
            [
                sys.executable, str(REPO / "scripts/compare_phase7_models.py"),
                "--train-images", str(msps_root / "train/images"),
                "--train-masks", str(msps_root / "train/masks"),
                "--test-images", str(msps_root / "test/images"),
                "--test-masks", str(msps_root / "test/masks"),
                "--output-dir", str(phase7_root),
                "--epochs", str(args.phase7_epochs), "--device", args.device,
            ],
            run_dir, steps,
        )
        phase8_report = _phase8_summary(
            phase7_root, run_dir / "phase8_geometry_summary.json"
        )
        steps.append({"step": "phase8_geometry", "status": "COMPLETE"})

        calibration_input = data_root.parent / "local" / "phase8" / "calibration_control_points.json"
        calibration_output = run_dir / "phase8_calibration.json"
        if calibration_input.is_file():
            _run_step(
                "phase8_planar_calibration",
                [
                    sys.executable, str(REPO / "scripts/calibrate_phase8.py"),
                    str(calibration_input), "--output", str(calibration_output),
                ],
                run_dir, steps,
            )
            cell_grid = data_root.parent / "local" / "phase8" / "cell_grid.json"
            phase7_experiment = Path(phase8_report["source_phase7_experiment"]).parent
            measure_command = [
                sys.executable, str(REPO / "scripts/measure_phase8_masks.py"),
                "--experiment-dir", str(phase7_experiment),
                "--calibration", str(calibration_output),
                "--output", str(run_dir / "phase8_calibrated_geometry.json"),
            ]
            if cell_grid.is_file():
                measure_command.extend(["--cell-grid", str(cell_grid)])
            _run_step("phase8_calibrated_geometry", measure_command, run_dir, steps)
        else:
            steps.append({
                "step": "phase8_calibrated_geometry",
                "status": "SKIPPED_NOT_CONFIGURED",
                "expected_input": str(calibration_input),
                "reason": "physical measurements require traceable fit and independent check fiducials",
            })

        if not args.skip_phase4_reference:
            quality = camera_root / "quality_reference_manifest.json"
            imaging = camera_root / "imaging_reference_manifest.json"
            if quality.is_file():
                _run_step(
                    "phase4_3_quality_calibration",
                    [
                        sys.executable, str(REPO / "scripts/calibrate_quality_thresholds.py"),
                        str(quality), "--output", str(run_dir / "phase4_3_camera_profile.json"),
                    ],
                    run_dir, steps,
                )
            else:
                steps.append({"step": "phase4_3_quality_calibration", "status": "SKIPPED_NOT_CONFIGURED"})
            if imaging.is_file():
                _run_step(
                    "phase4_3_imaging_reference",
                    [
                        sys.executable, str(REPO / "scripts/validate_imaging_reference.py"),
                        str(imaging), "--output", str(run_dir / "phase4_3_imaging_reference.json"),
                    ],
                    run_dir, steps,
                )
            else:
                steps.append({"step": "phase4_3_imaging_reference", "status": "SKIPPED_NOT_CONFIGURED"})

        if not args.skip_phase9_10_evidence:
            topology = annotation_root / "topology" / "manifest.json"
            electrical = annotation_root / "electrical" / "measurement_pairs.json"
            evidence_command = [
                sys.executable, str(REPO / "scripts/run_phase9_10_evidence.py"),
                "--output-dir", str(run_dir / "phase9_10_evidence"),
            ]
            found = False
            for label, path, flag in (
                ("phase9_topology", topology, "--topology-manifest"),
                ("phase10_measured_power", electrical, "--electrical-manifest"),
            ):
                if path.is_file():
                    evidence_command.extend([flag, str(path)])
                    found = True
                else:
                    steps.append({
                        "step": label, "status": "SKIPPED_NOT_CONFIGURED",
                        "expected_manifest": str(path),
                    })
            if found:
                _run_step("phase9_10_evidence", evidence_command, run_dir, steps)


        electrical_root = annotation_root / "electrical"
        feature_review = electrical_root / "phase10_feature_review.json"
        legacy_power_loss_input = electrical_root / "power_loss_calibration.json"
        assembled_power_loss_input = run_dir / "phase10_power_loss_input.json"
        if feature_review.is_file():
            if args.skip_phase9_10_evidence:
                raise RunStepError(
                    "Phase 10 feature assembly requires Phase 9 topology evidence; "
                    "remove --skip-phase9-10-evidence or omit phase10_feature_review.json"
                )
            geometry_report = run_dir / "phase8_calibrated_geometry.json"
            topology_report = run_dir / "phase9_10_evidence" / "phase9_topology_report.json"
            measurement_pairs = electrical_root / "measurement_pairs.json"
            calibration_artifact = run_dir / "phase8_calibration.json"
            _run_step(
                "phase10_feature_assembly",
                [
                    sys.executable, str(REPO / "scripts/build_phase10_power_features.py"),
                    "--geometry-report", str(geometry_report),
                    "--topology-report", str(topology_report),
                    "--feature-review", str(feature_review),
                    "--measurement-pairs", str(measurement_pairs),
                    "--calibration", str(calibration_artifact),
                    "--output", str(assembled_power_loss_input),
                ],
                run_dir, steps,
            )
            power_loss_input = assembled_power_loss_input
        else:
            power_loss_input = legacy_power_loss_input

        if power_loss_input.is_file():
            _run_step(
                "phase10_power_loss_model_calibration",
                [
                    sys.executable, str(REPO / "scripts/calibrate_phase10_power_model.py"),
                    str(power_loss_input),
                    "--output", str(run_dir / "phase10_power_loss_calibration.json"),
                ],
                run_dir, steps,
            )
        else:
            steps.append({
                "step": "phase10_power_loss_model_calibration",
                "status": "SKIPPED_NOT_CONFIGURED",
                "expected_input": str(power_loss_input),
                "reason": "requires Phase 8/9-linked reviewed features and paired measurements from at least eight independent specimens under one protocol and instrument calibration",
            })

        if not args.skip_phase11_runtime:
            image_count = sum(
                1 for path in elpv_root.rglob("*")
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            )
            if image_count == 0:
                raise RunStepError("ELPV contains no image files for Phase 11 file runtime")
            _run_step(
                "phase11_file_runtime",
                [
                    sys.executable, str(REPO / "scripts/run_capture_runtime.py"),
                    str(elpv_root),
                    "--config", str(REPO / "configs/imaging/elpv.yaml"),
                    "--output-dir", str(run_dir / "phase11_capture_processing"),
                    "--full-policy", "block",
                ],
                run_dir, steps,
            )
        else:
            steps.append({"step": "phase11_file_runtime", "status": "SKIPPED_BY_USER"})

        manifest["status"] = "SOFTWARE_PIPELINE_COMPLETE_PENDING_DOMAIN_REVIEW"
        manifest["completed_utc"] = datetime.now(timezone.utc).isoformat()
        write_json(run_dir / "run_manifest.json", manifest, allow_nan=False)
        print(json.dumps({
            "status": manifest["status"],
            "run_dir": str(run_dir),
            "completed_steps": sum(step["status"] == "COMPLETE" for step in steps),
            "skipped_steps": sum(step["status"].startswith("SKIPPED") for step in steps),
            "run_manifest": str(run_dir / "run_manifest.json"),
        }, indent=2))
        return 0
    except Exception as exc:
        manifest["status"] = "FAILED"
        manifest["error"] = {"type": type(exc).__name__, "message": str(exc)}
        manifest["completed_utc"] = datetime.now(timezone.utc).isoformat()
        write_json(run_dir / "run_manifest.json", manifest, allow_nan=False)
        print(f"Full run stopped: {exc}. Run state: {run_dir / 'run_manifest.json'}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
