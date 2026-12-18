"""Dataset-last local readiness checks for the consolidated Wameed run."""
from __future__ import annotations

from pathlib import Path

from .loaders.elpv import ELPVDatasetAdapter
from .loaders.supsi import SUPSIDatasetAdapter
from ..segmentation.msps import MSPSMaskDataset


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
            require_topology_annotations,
            "independently reviewed finger/busbar annotation manifest",
        ),
        (
            "electrical_measurement_pairs",
            root.parent / "annotations" / "electrical",
            ("measurement_pairs.json",),
            require_electrical_pairs,
            "specimen- and protocol-matched electrical comparison manifest",
        ),
    )
    for dataset_id, folder, required_files, required, description in optional_specs:
        missing = [name for name in required_files if not (folder / name).is_file()]
        if not missing:
            entries.append(_entry(
                dataset_id, folder, "READY",
                f"{description} present",
                manifest_files=list(required_files),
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
        if item.get("required") is True and item["status"] != "READY"
    )
    return {
        "schema_version": "wameed.local-dataset-readiness.v1",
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
            "pvel_ad": "excluded until written access and licence clearance",
            "ucf_and_benchmarkelimages": "excluded until licence and schema audit",
        },
    }
