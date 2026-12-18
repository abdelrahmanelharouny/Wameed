"""Dataset-last local readiness checks for the consolidated Wameed run."""
from __future__ import annotations

import json
from pathlib import Path

from .loaders.elpv import ELPVDatasetAdapter
from .loaders.supsi import SUPSIDatasetAdapter
from ..segmentation.msps import MSPSMaskDataset
from ..detection.coco import COCOBBoxDataset, PHASE6_CLASSES, split_by_specimen_group
from ..electrical.power_model import validate_power_loss_calibration_input
from ..electrical.features import validate_phase10_feature_review_manifest
from ..electrical.evidence import (
    validate_electrical_manifest,
    validate_topology_manifest,
)
from ..geometry.calibration import CellGrid, fit_planar_calibration


def _entry(dataset_id: str, path: Path, status: str, detail: str, **extra) -> dict:
    return {
        "dataset_id": dataset_id,
        "path": str(path),
        "status": status,
        "detail": detail,
        **extra,
    }


def check_dataset_readiness(
    data_root: str | Path = "data/raw",
    *,
    require_camera_reference: bool = False,
    require_topology_annotations: bool = False,
    require_electrical_pairs: bool = False,
    require_detection_annotations: bool = False,
    require_power_loss_calibration: bool = False,
) -> dict:
    """Inspect expected local data layouts without downloading or modifying files.

    ELPV, MSPS and SUPSI form the required research baseline. Camera-reference,
    human topology annotation and paired electrical evidence are separate
    evidence gates and can be made mandatory by the caller.
    """
    root = Path(data_root).expanduser().resolve()
    entries: list[dict] = []

    elpv_root = root / "elpv"
    try:
        samples = ELPVDatasetAdapter(elpv_root).load()
        if len(samples) != 2624:
            entries.append(_entry(
                "elpv", elpv_root, "INVALID",
                f"expected 2624 labelled image rows, found {len(samples)}",
                sample_count=len(samples),
            ))
        else:
            entries.append(_entry(
                "elpv", elpv_root, "READY",
                "labels.csv and all referenced images are present",
                sample_count=len(samples),
                licence="CC BY-NC-SA 4.0 (non-commercial)",
                task="four-level cell severity-proxy classification",
            ))
    except Exception as exc:
        entries.append(_entry(
            "elpv", elpv_root, "MISSING_OR_INVALID", str(exc),
            expected_layout="elpv/labels.csv and images referenced by labels.csv",
        ))

    msps_root = root / "msps"
    try:
        train = MSPSMaskDataset(
            msps_root / "train" / "images",
            msps_root / "train" / "masks",
            image_size=64,
        )
        test = MSPSMaskDataset(
            msps_root / "test" / "images",
            msps_root / "test" / "masks",
            image_size=64,
        )
        train_ids = {pair.sample_id.casefold() for pair in train.pairs}
        test_ids = {pair.sample_id.casefold() for pair in test.pairs}
        train_hashes = {pair.image_sha256 for pair in train.pairs}
        test_hashes = {pair.image_sha256 for pair in test.pairs}
        problems = []
        if len(train) != 1000:
            problems.append(f"expected 1000 official train pairs, found {len(train)}")
        if len(test) != 500:
            problems.append(f"expected 500 official test pairs, found {len(test)}")
        if train_ids & test_ids:
            problems.append("train/test sample IDs overlap")
        if train_hashes & test_hashes:
            problems.append("exact image hashes overlap across train/test")
        if not any(pair.has_defect for pair in train.pairs):
            problems.append("official training masks contain no positive image")
        if not any(pair.has_defect for pair in test.pairs):
            problems.append("official test masks contain no positive image")
        status = "INVALID" if problems else "READY"
        entries.append(_entry(
            "msps", msps_root, status,
            "; ".join(problems) if problems else "official train/test image-mask pairs are present and validated",
            train_pairs=len(train),
            test_pairs=len(test),
            train_positive_images=sum(pair.has_defect for pair in train.pairs),
            test_positive_images=sum(pair.has_defect for pair in test.pairs),
            licence="CC BY 4.0 (as declared by the dataset companion repository)",
            tasks=["one-class defect-region detection", "binary defect-region segmentation"],
            expected_layout="msps/train|test/images and msps/train|test/masks",
        ))
    except Exception as exc:
        entries.append(_entry(
            "msps", msps_root, "MISSING_OR_INVALID", str(exc),
            expected_layout="msps/train|test/images and msps/train|test/masks",
        ))

    supsi_root = root / "supsi" / "PV_EL_HDR_BW_Test_DB"
    try:
        samples = SUPSIDatasetAdapter(supsi_root).load()
        bw_complete = sum(sample.metadata.get("bw_image_path") is not None for sample in samples)
        hdr_complete = sum(sample.metadata.get("hdr_image_path") is not None for sample in samples)
        cells = sorted({sample.metadata.get("cell_id") for sample in samples})
        problems = []
        if len(samples) != 84:
            problems.append(f"expected 84 measurement sets, found {len(samples)}")
        if bw_complete != len(samples):
            problems.append(f"expected BW siblings for all sets, found {bw_complete}/{len(samples)}")
        if hdr_complete != len(samples):
            problems.append(f"expected HDR siblings for all sets, found {hdr_complete}/{len(samples)}")
        status = "INVALID" if problems else "READY"
        entries.append(_entry(
            "supsi", supsi_root, status,
            "; ".join(problems) if problems else "84 EL/BW/HDR sets and protocol metadata are present",
            measurement_sets=len(samples),
            cell_ids=cells,
            distinct_physical_cells=len(cells),
            bw_images=bw_complete,
            hdr_images=hdr_complete,
            licence="CC BY 4.0",
            task="protocol-bound measured electrical metadata; not an independent specimen benchmark",
            expected_layout="supsi/PV_EL_HDR_BW_Test_DB/data/ELPV_DATA_SMALL.CSV and images/{EL,BW,HDR}",
        ))
    except Exception as exc:
        entries.append(_entry(
            "supsi", supsi_root, "MISSING_OR_INVALID", str(exc),
            expected_layout="supsi/PV_EL_HDR_BW_Test_DB/data/ELPV_DATA_SMALL.CSV and images/{EL,BW,HDR}",
        ))


    detection_root = root.parent / "annotations" / "detection"
    detection_train_images = detection_root / "train" / "images"
    detection_train_json = detection_root / "train" / "instances.json"
    detection_test_images = detection_root / "test" / "images"
    detection_test_json = detection_root / "test" / "instances.json"
    if detection_train_json.is_file() and detection_test_json.is_file():
        try:
            detection_train = COCOBBoxDataset(
                detection_train_images, detection_train_json,
                required_classes=PHASE6_CLASSES,
            )
            detection_test = COCOBBoxDataset(
                detection_test_images, detection_test_json,
                required_classes=PHASE6_CLASSES,
            )
            if detection_train.class_names != detection_test.class_names:
                raise ValueError("training and held-out COCO class taxonomies differ")
            _, _, train_groups, validation_groups = split_by_specimen_group(
                detection_train, seed=42, validation_fraction=0.20
            )
            test_groups = set(detection_test.specimen_groups)
            overlap = (set(train_groups) | set(validation_groups)) & test_groups
            if overlap:
                raise ValueError(
                    f"specimen groups leak between train/validation and held-out test: {sorted(overlap)}"
                )
            missing_test = [
                name for name, count in detection_test.category_counts.items() if count == 0
            ]
            if missing_test:
                raise ValueError(
                    f"held-out test annotations are missing classes: {missing_test}"
                )
            entries.append(_entry(
                "phase6_multiclass_annotations", detection_root, "READY",
                "reviewed COCO annotations and specimen-disjoint train/validation/test groups validated",
                required=require_detection_annotations,
                classes=list(detection_train.class_names),
                train_images=len(detection_train),
                held_out_test_images=len(detection_test),
                train_validation_specimen_groups=len(set(train_groups) | set(validation_groups)),
                test_specimen_groups=len(test_groups),
            ))
        except Exception as exc:
            entries.append(_entry(
                "phase6_multiclass_annotations", detection_root, "INVALID",
                str(exc), required=require_detection_annotations,
            ))
    else:
        detection_paths = (
            detection_train_images,
            detection_train_json,
            detection_test_images,
            detection_test_json,
        )
        partial_inputs_present = any(path.exists() for path in detection_paths)
        status = (
            "INVALID" if partial_inputs_present
            else "MISSING_OR_INVALID" if require_detection_annotations
            else "NOT_CONFIGURED"
        )
        entries.append(_entry(
            "phase6_multiclass_annotations", detection_root, status,
            "partial reviewed COCO input found; both train and held-out test images/instances.json are required"
            if partial_inputs_present else
            "expected reviewed COCO files under train/instances.json and test/instances.json",
            required=require_detection_annotations,
        ))

    electrical_root = root.parent / "annotations" / "electrical"
    power_manifest = electrical_root / "power_loss_calibration.json"
    feature_review_manifest = electrical_root / "phase10_feature_review.json"
    feature_review_present = feature_review_manifest.is_file()
    feature_review_ready = False
    if feature_review_present:
        try:
            feature_review = validate_phase10_feature_review_manifest(feature_review_manifest)
            required_sources = (
                electrical_root / "measurement_pairs.json",
                root.parent / "annotations" / "topology" / "manifest.json",
                root.parent / "local" / "phase8" / "calibration_control_points.json",
                root.parent / "local" / "phase8" / "cell_grid.json",
            )
            missing_sources = [str(path) for path in required_sources if not path.is_file()]
            if missing_sources:
                raise ValueError(
                    "feature review requires linked electrical, topology, calibration and "
                    f"cell-grid inputs; missing: {missing_sources}"
                )
            review_ids = {
                row["sample_id"]: row["specimen_id"]
                for row in json.loads(feature_review_manifest.read_text(encoding="utf-8"))["samples"]
            }
            topology_payload = json.loads(
                (root.parent / "annotations" / "topology" / "manifest.json").read_text(encoding="utf-8")
            )
            topology_ids = {
                row.get("sample_id") for row in topology_payload.get("samples", [])
                if isinstance(row, dict)
            }
            electrical_payload = json.loads(
                (electrical_root / "measurement_pairs.json").read_text(encoding="utf-8")
            )
            electrical_pairs = electrical_payload.get("pairs")
            if electrical_payload.get("schema_version") != "wameed.electrical-measurement-pairs.v1" or not isinstance(electrical_pairs, list) or not electrical_pairs:
                raise ValueError("measurement_pairs.json has no valid non-empty pairs list")
            paired_samples = set()
            for pair in electrical_pairs:
                if not isinstance(pair, dict):
                    raise ValueError("measurement_pairs.json entries must be objects")
                sample_id = pair.get("sample_id")
                if not isinstance(sample_id, str):
                    raise ValueError("every electrical pair needs a top-level sample_id")
                paired_samples.add(sample_id)
            missing_electrical_samples = sorted(set(review_ids) - paired_samples)
            if missing_electrical_samples:
                raise ValueError(
                    "reviewed visual samples are missing paired electrical measurements: "
                    f"{missing_electrical_samples}"
                )
            missing_topology_samples = sorted(set(review_ids) - topology_ids)
            if missing_topology_samples:
                raise ValueError(
                    "Phase 9 topology manifest is missing reviewed sample IDs: "
                    f"{missing_topology_samples}"
                )
            for pair in electrical_pairs:
                sample_id = pair.get("sample_id")
                if not isinstance(sample_id, str) or sample_id not in review_ids:
                    raise ValueError(
                        f"electrical pair {pair.get('pair_id')} has no matching reviewed sample_id"
                    )
                if sample_id not in topology_ids:
                    raise ValueError(
                        f"Phase 9 topology manifest is missing sample_id {sample_id}"
                    )
                reference_specimen = pair.get("reference", {}).get("specimen_id")
                observed_specimen = pair.get("observed", {}).get("specimen_id")
                expected_specimen = review_ids[sample_id]
                if reference_specimen != expected_specimen or observed_specimen != expected_specimen:
                    raise ValueError(
                        f"electrical pair specimen_id does not match reviewed sample {sample_id}"
                    )
            feature_review_ready = True
            entries.append(_entry(
                "phase10_visual_feature_review", feature_review_manifest, "READY",
                "reviewed feature counts and crack-mask hashes validated; linked Phase 8/9 "
                "and electrical sources are present for full-run assembly",
                required=require_power_loss_calibration,
                reviewed_samples=feature_review["reviewed_sample_count"],
                calibration_id=feature_review["calibration_id"],
            ))
        except Exception as exc:
            entries.append(_entry(
                "phase10_visual_feature_review", feature_review_manifest, "INVALID",
                str(exc), required=require_power_loss_calibration,
            ))

    if power_manifest.is_file():
        try:
            power_readiness = validate_power_loss_calibration_input(power_manifest)
            entries.append(_entry(
                "phase10_power_loss_calibration", power_manifest, "READY",
                "paired measured-power input passed specimen/protocol/calibration validation",
                required=require_power_loss_calibration,
                sample_count=power_readiness["sample_count"],
                independent_specimen_count=power_readiness["independent_specimen_count"],
                protocol_id=power_readiness["protocol_id"],
                instrument_calibration_id=power_readiness["instrument_calibration_id"],
            ))
        except Exception as exc:
            entries.append(_entry(
                "phase10_power_loss_calibration", power_manifest, "INVALID",
                str(exc), required=require_power_loss_calibration,
            ))
    elif feature_review_ready:
        entries.append(_entry(
            "phase10_power_loss_calibration", power_manifest, "READY",
            "Phase 10 input will be assembled during the full run from Phase 8 calibrated "
            "geometry, Phase 9 topology evidence, reviewed feature counts and matched "
            "electrical measurement pairs",
            required=require_power_loss_calibration,
            input_assembly="DEFERRED_UNTIL_PHASE8_AND_PHASE9_OUTPUTS_EXIST",
        ))
    else:
        entries.append(_entry(
            "phase10_power_loss_calibration", power_manifest,
            "MISSING_OR_INVALID" if require_power_loss_calibration else "NOT_CONFIGURED",
            "neither a direct calibration input nor a complete reviewed feature-assembly input was supplied; requires paired measurements from at least eight independent physical specimens",
            required=require_power_loss_calibration,
        ))


    calibration_root = root.parent / "local" / "phase8"
    calibration_input = calibration_root / "calibration_control_points.json"
    cell_grid_path = calibration_root / "cell_grid.json"
    if calibration_input.is_file():
        try:
            calibration_payload = json.loads(
                calibration_input.read_text(encoding="utf-8")
            )
            calibration = fit_planar_calibration(
                calibration_payload["pixel_points"],
                calibration_payload["physical_points_mm"],
                check_pixel_points=calibration_payload["check_pixel_points"],
                check_physical_points_mm=calibration_payload["check_physical_points_mm"],
                image_shape_hw=calibration_payload["image_shape_hw"],
                source_image_sha256=calibration_payload["source_image_sha256"],
                reference_description=calibration_payload["reference_description"],
                coordinate_frame=calibration_payload.get(
                    "coordinate_frame", "module_plane_mm"
                ),
                max_rms_error_mm=float(
                    calibration_payload.get("max_rms_error_mm", 0.50)
                ),
                max_check_error_mm=float(
                    calibration_payload.get("max_check_error_mm", 0.75)
                ),
                target_uncertainty_mm=float(
                    calibration_payload.get("target_uncertainty_mm", 0.0)
                ),
                distortion_correction_id=calibration_payload.get(
                    "distortion_correction_id"
                ),
            )
            grid = None
            if cell_grid_path.is_file():
                grid = CellGrid(
                    **json.loads(cell_grid_path.read_text(encoding="utf-8"))
                )
            if feature_review_present and grid is None:
                raise ValueError("Phase 10 feature assembly requires local/phase8/cell_grid.json")
            if feature_review_present:
                review_payload = json.loads(
                    feature_review_manifest.read_text(encoding="utf-8")
                )
                if review_payload.get("calibration_id") != calibration["calibration_id"]:
                    raise ValueError(
                        "Phase 10 feature review calibration_id does not match fitted Phase 8 calibration"
                    )
            entries.append(_entry(
                "phase8_planar_calibration", calibration_root, "READY",
                "fit fiducials and independent check fiducials passed calibration tolerances",
                calibration_id=calibration["calibration_id"],
                fit_rms_error_mm=calibration["quality"]["fit_rms_reprojection_error_mm"],
                independent_check_rms_error_mm=calibration["quality"]["independent_check_rms_error_mm"],
                cell_grid_configured=grid is not None,
            ))
        except Exception as exc:
            entries.append(_entry(
                "phase8_planar_calibration", calibration_root, "INVALID",
                str(exc),
            ))
    else:
        status = (
            "MISSING_OR_INVALID" if feature_review_present
            else "INVALID" if cell_grid_path.exists()
            else "NOT_CONFIGURED"
        )
        entries.append(_entry(
            "phase8_planar_calibration", calibration_root, status,
            "cell_grid.json was supplied without its required calibration_control_points.json"
            if cell_grid_path.exists() else
            "optional physical calibration requires measured fit and independent check fiducials",
        ))

    optional_specs = (
        (
            "camera_reference",
            root.parent / "local" / "phase4.3" / "camera-a",
            ("quality_reference_manifest.json", "imaging_reference_manifest.json"),
            require_camera_reference,
            "real-camera calibration and imaging-reference manifests",
        ),
        (
            "topology_annotations",
            root.parent / "annotations" / "topology",
            ("manifest.json",),
            require_topology_annotations or feature_review_present,
            "independently reviewed finger/busbar annotation manifest",
        ),
        (
            "electrical_measurement_pairs",
            root.parent / "annotations" / "electrical",
            ("measurement_pairs.json",),
            require_electrical_pairs or feature_review_present,
            "specimen- and protocol-matched electrical comparison manifest",
        ),
    )
    for dataset_id, folder, required_files, required, description in optional_specs:
        missing = [name for name in required_files if not (folder / name).is_file()]
        if not missing:
            try:
                validation_details = {}
                if dataset_id == "topology_annotations":
                    topology_report = validate_topology_manifest(folder / "manifest.json")
                    validation_details = {
                        "reviewed_samples": topology_report["sample_count"],
                        "graph_analysis_performed": True,
                    }
                elif dataset_id == "electrical_measurement_pairs":
                    electrical_report = validate_electrical_manifest(
                        folder / "measurement_pairs.json"
                    )
                    validation_details = {
                        "comparable_measurement_pairs": electrical_report["pair_count"],
                        "measured_comparison_performed": True,
                    }
                entries.append(_entry(
                    dataset_id, folder, "READY",
                    f"{description} present and schema/evidence validated",
                    manifest_files=list(required_files),
                    **validation_details,
                ))
            except Exception as exc:
                entries.append(_entry(
                    dataset_id, folder, "INVALID",
                    f"{description} failed validation: {exc}",
                    manifest_files=list(required_files),
                ))
        elif any((folder / name).exists() for name in required_files) or (
            dataset_id == "topology_annotations" and (folder / "samples").exists()
        ):
            entries.append(_entry(
                dataset_id, folder, "INVALID",
                f"partial evidence supplied; missing required files: {missing}",
                required=required,
            ))
        elif required:
            entries.append(_entry(
                dataset_id, folder, "MISSING_OR_INVALID",
                f"{description} required but missing: {missing}",
                required=True,
            ))
        else:
            entries.append(_entry(
                dataset_id, folder, "NOT_CONFIGURED",
                f"optional evidence not supplied; expected: {missing}",
                required=False,
            ))

    core_ids = {"elpv", "msps", "supsi"}
    blockers = [
        item for item in entries
        if item["dataset_id"] in core_ids and item["status"] != "READY"
    ]
    blockers.extend(
        item for item in entries
        if item not in blockers and (
            item["status"] in {"INVALID", "MISSING_OR_INVALID"}
            or (item.get("required") is True and item["status"] != "READY")
        )
    )
    return {
        "schema_version": "wameed.local-dataset-readiness.v2",
        "data_root": str(root),
        "status": "READY" if not blockers else "BLOCKED",
        "ready_for_training": not blockers,
        "datasets": entries,
        "blockers": [
            {
                "dataset_id": item["dataset_id"],
                "path": item["path"],
                "detail": item["detail"],
            }
            for item in blockers
        ],
        "policy": {
            "downloads_performed": False,
            "source_files_modified": False,
            "raw_datasets_committed_to_git": False,
            "elpv_semantics": "cell severity proxy, not defect type",
            "msps_semantics": "one-class binary defect region for detection and segmentation",
            "supsi_semantics": (
                "two physical cells with repeated states; protocol-specific proof-of-concept only"
            ),
            "phase6_multiclass": (
                "requires independently reviewed COCO boxes and stable specimen_group IDs; "
                "MSPS binary masks are not used to invent defect subtypes"
            ),
            "phase10_power_loss": (
                "requires paired measured power, one protocol, one instrument calibration, "
                "and at least eight independent physical specimens"
            ),
            "pvel_ad": "excluded until written access and licence clearance",
            "ucf_and_benchmarkelimages": "excluded until licence and schema audit",
        },
    }
