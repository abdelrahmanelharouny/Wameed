"""Traceable assembly of Phase 8/9 visual evidence and Phase 10 measurements.

Only calibrated visual area and a separately reviewed crack mask are measured
automatically. Finger and busbar counts remain explicit human-reviewed values.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image

from ..geometry.calibration import (
    CellGrid,
    calibrated_geometry_metrics,
    load_calibration,
    map_xy_to_cell,
)
from .power import ElectricalMeasurement, compare_measured_power
from .power_model import validate_power_loss_calibration_input


class PowerFeatureAssemblyError(ValueError):
    """Raised when visual and electrical evidence cannot be joined safely."""


def _load_json(path: str | Path, label: str) -> tuple[Path, dict]:
    source = Path(path).expanduser().resolve()
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PowerFeatureAssemblyError(f"cannot read {label}: {exc}") from exc
    if not isinstance(payload, dict):
        raise PowerFeatureAssemblyError(f"{label} must be a JSON object")
    return source, payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text(record: dict, key: str, label: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise PowerFeatureAssemblyError(f"{label}.{key} is required")
    return value.strip()


def _number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PowerFeatureAssemblyError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise PowerFeatureAssemblyError(f"{label} must be finite and non-negative")
    return result


def _count(record: dict, key: str, label: str, *, minimum: int = 0) -> int:
    value = record.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise PowerFeatureAssemblyError(
            f"{label}.{key} must be an integer >= {minimum}"
        )
    return value


def _verified_file(root: Path, relative: str, expected_hash: str, label: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise PowerFeatureAssemblyError(f"{label} path is required")
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise PowerFeatureAssemblyError(f"{label} path escapes its manifest directory") from exc
    if not path.is_file():
        raise PowerFeatureAssemblyError(f"{label} file does not exist: {relative}")
    if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash):
        raise PowerFeatureAssemblyError(f"{label} must include a SHA-256 digest")
    if _sha256(path) != expected_hash.lower():
        raise PowerFeatureAssemblyError(f"{label} SHA-256 mismatch: {relative}")
    return path


def validate_phase10_feature_review_manifest(source: str | Path | dict) -> dict:
    """Validate the reviewed per-sample feature counts and crack-mask provenance."""
    root = None
    if isinstance(source, dict):
        payload = source
    else:
        manifest_path, payload = _load_json(source, "Phase 10 feature review manifest")
        root = manifest_path.parent

    if payload.get("schema_version") != "wameed.phase10-feature-review.v1":
        raise PowerFeatureAssemblyError("unsupported Phase 10 feature review schema")
    calibration_id = _text(payload, "calibration_id", "feature review manifest")
    samples = payload.get("samples")
    if not isinstance(samples, list) or not samples:
        raise PowerFeatureAssemblyError("feature review samples must be a non-empty list")

    seen_ids: set[str] = set()
    reviewers: set[str] = set()
    for index, row in enumerate(samples):
        label = f"feature review sample {index}"
        if not isinstance(row, dict):
            raise PowerFeatureAssemblyError(f"{label} must be an object")
        sample_id = _text(row, "sample_id", label)
        if sample_id in seen_ids:
            raise PowerFeatureAssemblyError(f"duplicate feature review sample_id: {sample_id}")
        seen_ids.add(sample_id)
        _text(row, "specimen_id", label)
        cell_id = _text(row, "cell_id", label)
        if not re.fullmatch(r"R[0-9]+C[0-9]+", cell_id):
            raise PowerFeatureAssemblyError(f"{label}.cell_id must look like R01C01")
        if row.get("review_status") != "REVIEWED":
            raise PowerFeatureAssemblyError(f"{label} must have review_status=REVIEWED")
        if row.get("geometry_review_status") != "REVIEWED":
            raise PowerFeatureAssemblyError(
                f"{label} must have geometry_review_status=REVIEWED"
            )
        reviewers.add(_text(row, "reviewer_id", label))
        reviewers.add(_text(row, "geometry_reviewer_id", label))
        _text(row, "crack_mask_path", label)
        crack_hash = _text(row, "crack_mask_sha256", label)
        if not re.fullmatch(r"[0-9a-fA-F]{64}", crack_hash):
            raise PowerFeatureAssemblyError(f"{label}.crack_mask_sha256 must be a SHA-256 digest")
        expected = _count(row, "expected_finger_count", label, minimum=1)
        for key in ("interrupted_finger_count", "disconnected_finger_count"):
            value = _count(row, key, label)
            if value > expected:
                raise PowerFeatureAssemblyError(f"{label}.{key} exceeds expected_finger_count")
        _count(row, "busbar_discontinuity_count", label)
        if root is not None:
            _verified_file(
                root, row["crack_mask_path"], crack_hash, f"crack mask for {sample_id}"
            )

    return {
        "schema_version": "wameed.phase10-feature-review-readiness.v1",
        "status": "VALID_REVIEW_INPUT",
        "calibration_id": calibration_id,
        "reviewed_sample_count": len(samples),
        "unique_reviewer_count": len(reviewers),
        "mask_hashes_verified": root is not None,
    }


def _check_cell_id(cell_id: str, grid: CellGrid) -> None:
    match = re.fullmatch(r"R([0-9]+)C([0-9]+)", cell_id)
    if match is None:
        raise PowerFeatureAssemblyError(f"invalid cell_id {cell_id!r}")
    row, column = (int(part) for part in match.groups())
    if not (1 <= row <= grid.rows and 1 <= column <= grid.columns):
        raise PowerFeatureAssemblyError(
            f"cell_id {cell_id} is outside the configured {grid.rows}x{grid.columns} grid"
        )


def _check_mask_scope(
    metrics: dict, sample_id: str, cell_id: str, grid: CellGrid
) -> None:
    components = metrics.get("components", [])
    if not isinstance(components, list):
        raise PowerFeatureAssemblyError(f"components must be a list for sample {sample_id}")
    for component in components:
        assignment = component.get("cell_assignment")
        if not isinstance(assignment, dict) or assignment.get("location_type") != "cell":
            raise PowerFeatureAssemblyError(
                f"a component for sample {sample_id} is not mapped inside a physical cell"
            )
        if assignment.get("cell_id") != cell_id:
            raise PowerFeatureAssemblyError(
                f"sample {sample_id} contains a component in {assignment.get('cell_id')}, "
                f"not the reviewed target cell {cell_id}"
            )
        corners = np.asarray(component.get("bbox_corners_xy_mm", []), dtype=np.float64)
        if corners.shape != (4, 2) or not np.isfinite(corners).all():
            raise PowerFeatureAssemblyError(
                f"sample {sample_id} component is missing finite calibrated bounding-box corners"
            )
        corner_assignments = [
            map_xy_to_cell(float(point[0]), float(point[1]), grid)
            for point in corners
        ]
        if any(
            item.get("location_type") != "cell" or item.get("cell_id") != cell_id
            for item in corner_assignments
        ):
            raise PowerFeatureAssemblyError(
                f"sample {sample_id} component bounding box crosses the reviewed cell boundary "
                f"for {cell_id}"
            )


def _topology_summary(item: dict, sample_id: str) -> dict:
    result = item.get("result")
    if not isinstance(result, dict) or result.get("schema_version") != "wameed.conductor-graph.v1":
        raise PowerFeatureAssemblyError(f"Phase 9 graph result is invalid for {sample_id}")
    if result.get("electrical_state") != "NOT_MEASURED" or result.get("c06_asserted") is not False:
        raise PowerFeatureAssemblyError(
            f"Phase 9 result for {sample_id} contains an unsupported electrical assertion"
        )
    observed = result.get("observed_counts")
    if not isinstance(observed, dict):
        raise PowerFeatureAssemblyError(f"Phase 9 observed_counts are missing for {sample_id}")
    return {
        "topology_reviewer_id": _text(item, "reviewer_id", f"Phase 9 sample {sample_id}"),
        "observed_busbar_regions": int(observed.get("busbar_regions", 0)),
        "observed_finger_segments": int(
            observed.get("finger_segments_after_reviewed_exclusions", 0)
        ),
        "isolated_finger_segment_count": len(result.get("isolated_finger_segment_nodes", [])),
        "visible_unconnected_busbar_pair_count": len(
            result.get("visible_unconnected_busbar_pairs", [])
        ),
        "connected_component_count": int(result.get("connected_component_count", 0)),
        "graph_review_status": result.get("review_status", "REVIEW_REQUIRED"),
        "electrical_state": "NOT_MEASURED",
        "c06_asserted": False,
    }


def assemble_phase10_power_loss_input(
    *,
    geometry_report_path: str | Path,
    topology_report_path: str | Path,
    feature_review_manifest_path: str | Path,
    measurement_pairs_manifest_path: str | Path,
    calibration_path: str | Path,
    minimum_specimens: int = 8,
) -> dict:
    """Join Phase 8, Phase 9, reviewed features and paired electrical readings."""
    geometry_path, geometry = _load_json(geometry_report_path, "Phase 8 geometry report")
    topology_path, topology = _load_json(topology_report_path, "Phase 9 topology report")
    review_path, review = _load_json(
        feature_review_manifest_path, "Phase 10 feature review manifest"
    )
    electrical_path, electrical = _load_json(
        measurement_pairs_manifest_path, "electrical measurement-pairs manifest"
    )
    calibration_file = Path(calibration_path).expanduser().resolve()
    calibration = load_calibration(calibration_file)

    if geometry.get("schema_version") != "wameed.phase8-calibrated-mask-report.v1":
        raise PowerFeatureAssemblyError("unsupported Phase 8 calibrated geometry report")
    if topology.get("schema_version") != "wameed.topology-evidence-report.v1":
        raise PowerFeatureAssemblyError("unsupported Phase 9 topology evidence report")
    if electrical.get("schema_version") != "wameed.electrical-measurement-pairs.v1":
        raise PowerFeatureAssemblyError("unsupported electrical measurement-pairs manifest")
    if topology.get("electrical_state") != "NOT_MEASURED" or topology.get("c06_asserted") is not False:
        raise PowerFeatureAssemblyError("Phase 9 must remain NOT_MEASURED and c06_asserted=false")

    calibration_id = _text(geometry, "calibration_id", "Phase 8 report")
    phase7_root = Path(
        _text(geometry, "source_phase7_experiment", "Phase 8 report")
    ).expanduser().resolve()
    if not phase7_root.is_dir():
        raise PowerFeatureAssemblyError(
            f"Phase 8 source Phase 7 experiment directory does not exist: {phase7_root}"
        )
    if calibration.get("calibration_id") != calibration_id:
        raise PowerFeatureAssemblyError("calibration artifact does not match Phase 8 report")
    if geometry.get("calibration_record_sha256") != calibration.get("record_sha256"):
        raise PowerFeatureAssemblyError("Phase 8 report calibration digest does not match calibration artifact")
    review_readiness = validate_phase10_feature_review_manifest(review)
    if review_readiness["calibration_id"] != calibration_id:
        raise PowerFeatureAssemblyError("feature review calibration_id does not match Phase 8")

    raw_grid = geometry.get("cell_grid")
    if not isinstance(raw_grid, dict):
        raise PowerFeatureAssemblyError("Phase 8 report must include its physical cell_grid")
    try:
        grid = CellGrid(**raw_grid)
    except Exception as exc:
        raise PowerFeatureAssemblyError(f"invalid Phase 8 cell_grid: {exc}") from exc
    cell_area = grid.cell_width_mm * grid.cell_height_mm
    cell_diagonal = math.hypot(grid.cell_width_mm, grid.cell_height_mm)

    geometry_rows = geometry.get("results")
    topology_rows = topology.get("results")
    review_rows = review.get("samples")
    pairs = electrical.get("pairs")
    for label, values in (
        ("Phase 8 results", geometry_rows),
        ("Phase 9 results", topology_rows),
        ("feature review samples", review_rows),
        ("electrical pairs", pairs),
    ):
        if not isinstance(values, list) or not values:
            raise PowerFeatureAssemblyError(f"{label} must be a non-empty list")

    def index_by_sample(rows: list[dict], label: str) -> dict[str, dict]:
        output: dict[str, dict] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise PowerFeatureAssemblyError(f"{label} entries must be objects")
            sample_id = _text(row, "sample_id", label)
            if sample_id in output:
                raise PowerFeatureAssemblyError(f"duplicate {label} sample_id: {sample_id}")
            output[sample_id] = row
        return output

    geometry_by_id = index_by_sample(geometry_rows, "Phase 8")
    topology_by_id = index_by_sample(topology_rows, "Phase 9")
    review_by_id = index_by_sample(review_rows, "feature review")

    features_by_sample: dict[str, dict] = {}
    topology_by_sample: dict[str, dict] = {}
    for sample_id, annotation in review_by_id.items():
        if sample_id not in geometry_by_id:
            raise PowerFeatureAssemblyError(f"Phase 8 geometry is missing sample_id {sample_id}")
        if sample_id not in topology_by_id:
            raise PowerFeatureAssemblyError(f"Phase 9 topology is missing sample_id {sample_id}")
        cell_id = annotation["cell_id"]
        _check_cell_id(cell_id, grid)

        geometry_row = geometry_by_id[sample_id]
        _verified_file(
            phase7_root,
            _text(geometry_row, "prediction_mask", f"Phase 8 sample {sample_id}"),
            _text(
                geometry_row, "prediction_mask_sha256",
                f"Phase 8 sample {sample_id}"
            ),
            f"Phase 8 defect mask for {sample_id}",
        )
        metrics = geometry_row.get("metrics")
        if not isinstance(metrics, dict) or metrics.get("physical_measurements_available") is not True:
            raise PowerFeatureAssemblyError(f"calibrated Phase 8 geometry is unavailable for {sample_id}")
        if metrics.get("calibration_id") != calibration_id:
            raise PowerFeatureAssemblyError(f"Phase 8 sample {sample_id} uses a different calibration")
        area_mm2 = _number(
            metrics.get("defect_area_mm2_planar"), f"{sample_id}.defect_area_mm2_planar"
        )
        area_fraction = area_mm2 / cell_area
        if area_fraction > 1.0 + 1e-6:
            raise PowerFeatureAssemblyError(
                f"defect area for {sample_id} exceeds its reviewed physical target-cell area"
            )
        _check_mask_scope(metrics, sample_id, cell_id, grid)

        crack_mask_file = _verified_file(
            review_path.parent,
            annotation["crack_mask_path"],
            annotation["crack_mask_sha256"],
            f"crack mask for {sample_id}",
        )
        try:
            with Image.open(crack_mask_file) as image:
                crack_mask = np.asarray(image.convert("L"), dtype=np.uint8)
            crack_metrics = calibrated_geometry_metrics(
                crack_mask, calibration, cell_grid=grid
            )
        except Exception as exc:
            raise PowerFeatureAssemblyError(
                f"cannot measure reviewed crack-only mask for {sample_id}: {exc}"
            ) from exc
        _check_mask_scope(crack_metrics, sample_id, cell_id, grid)
        crack_length = _number(
            crack_metrics["skeleton_length_mm_planar"], f"{sample_id}.crack_length_mm"
        )

        expected = annotation["expected_finger_count"]
        topology_by_sample[sample_id] = _topology_summary(topology_by_id[sample_id], sample_id)
        features_by_sample[sample_id] = {
            "defect_area_fraction": min(area_fraction, 1.0),
            "crack_length_mm_per_cell_diagonal": crack_length / cell_diagonal,
            "interrupted_finger_fraction": annotation["interrupted_finger_count"] / expected,
            "disconnected_finger_fraction": annotation["disconnected_finger_count"] / expected,
            "busbar_discontinuity_count": annotation["busbar_discontinuity_count"],
        }

    seen_pairs: set[str] = set()
    seen_measurements: set[str] = set()
    used_samples: set[str] = set()
    output_rows = []
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            raise PowerFeatureAssemblyError(f"electrical pair {index} must be an object")
        pair_id = _text(pair, "pair_id", f"electrical pair {index}")
        if pair_id in seen_pairs:
            raise PowerFeatureAssemblyError(f"duplicate electrical pair_id: {pair_id}")
        seen_pairs.add(pair_id)
        sample_id = _text(pair, "sample_id", f"electrical pair {pair_id}")
        if sample_id not in features_by_sample:
            raise PowerFeatureAssemblyError(f"electrical pair {pair_id} references unknown sample_id {sample_id}")
        try:
            reference = ElectricalMeasurement(**pair["reference"])
            observed = ElectricalMeasurement(**pair["observed"])
            comparison = compare_measured_power(reference, observed)
        except (KeyError, TypeError, ValueError) as exc:
            raise PowerFeatureAssemblyError(f"electrical pair {pair_id} is invalid: {exc}") from exc

        if reference.specimen_id != review_by_id[sample_id]["specimen_id"]:
            raise PowerFeatureAssemblyError(
                f"specimen_id mismatch for sample {sample_id}: visual review names "
                f"{review_by_id[sample_id]['specimen_id']}, electrical pair names {reference.specimen_id}"
            )
        for measurement_id in (reference.measurement_id, observed.measurement_id):
            if measurement_id in seen_measurements:
                raise PowerFeatureAssemblyError(
                    f"electrical measurement_id is reused across pairs: {measurement_id}"
                )
            seen_measurements.add(measurement_id)
        if comparison["reference"]["output_power_w"] <= 0 or comparison["observed"]["output_power_w"] <= 0:
            raise PowerFeatureAssemblyError(f"electrical pair {pair_id} must have positive power readings")

        used_samples.add(sample_id)
        output_rows.append({
            "sample_id": sample_id,
            "specimen_id": reference.specimen_id,
            "measurement_id": pair_id,
            "reference_measurement_id": reference.measurement_id,
            "observed_measurement_id": observed.measurement_id,
            "reference_power_w": comparison["reference"]["output_power_w"],
            "observed_power_w": comparison["observed"]["output_power_w"],
            "reference_uncertainty_w": comparison["reference"]["output_power_uncertainty_w"],
            "observed_uncertainty_w": comparison["observed"]["output_power_uncertainty_w"],
            "reference_protocol_id": reference.protocol_id,
            "observed_protocol_id": observed.protocol_id,
            "reference_condition_id": reference.condition_id,
            "observed_condition_id": observed.condition_id,
            "reference_instrument_calibration_id": reference.instrument_calibration_id,
            "observed_instrument_calibration_id": observed.instrument_calibration_id,
            "features": features_by_sample[sample_id],
            "evidence": {
                "geometry_sample_id": sample_id,
                "geometry_calibration_id": calibration_id,
                "topology_sample_id": sample_id,
                "topology": topology_by_sample[sample_id],
                "feature_review_status": "REVIEWED",
                "feature_reviewer_id": review_by_id[sample_id]["reviewer_id"],
                "geometry_review_status": "REVIEWED",
                "geometry_reviewer_id": review_by_id[sample_id]["geometry_reviewer_id"],
                "defect_mask_sha256": geometry_by_id[sample_id]["prediction_mask_sha256"],
                "crack_mask_sha256": review_by_id[sample_id]["crack_mask_sha256"],
                "crack_length_mm": (
                    features_by_sample[sample_id]["crack_length_mm_per_cell_diagonal"]
                    * cell_diagonal
                ),
                "target_cell_id": review_by_id[sample_id]["cell_id"],
            },
        })

    if used_samples != set(review_by_id):
        unused = sorted(set(review_by_id) - used_samples)
        raise PowerFeatureAssemblyError(
            f"feature review samples have no matched electrical pair: {unused}"
        )

    output = {
        "schema_version": "wameed.power-loss-calibration-input.v1",
        "assembly": {
            "schema_version": "wameed.phase10-feature-assembly.v1",
            "method": "phase8_calibrated_geometry_plus_phase9_reviewed_topology_plus_phase10_feature_review",
            "calibration_id": calibration_id,
            "cell_grid": raw_grid,
            "feature_semantics": {
                "defect_area_fraction": "Phase 8 calibrated visual defect-mask area divided by measured target-cell area; not electrically inactive area.",
                "crack_length_mm_per_cell_diagonal": "Skeleton length of a separately reviewed, SHA-256-verified crack-only mask, measured with the Phase 8 calibration and divided by cell diagonal.",
                "interrupted_finger_fraction": "Reviewer-counted interrupted fingers divided by reviewer-declared expected finger count.",
                "disconnected_finger_fraction": "Reviewer-counted disconnected fingers divided by reviewer-declared expected finger count; Phase 9 graph is attached as evidence, not treated as an electrical test.",
                "busbar_discontinuity_count": "Reviewer-counted visible busbar discontinuities; Phase 9 graph connectivity is supporting visual-topology evidence only.",
            },
            "source_sha256": {
                "phase8_geometry_report": _sha256(geometry_path),
                "phase9_topology_report": _sha256(topology_path),
                "phase10_feature_review_manifest": _sha256(review_path),
                "electrical_measurement_pairs_manifest": _sha256(electrical_path),
                "calibration_artifact": _sha256(calibration_file),
            },
            "paired_measurement_count": len(output_rows),
            "visual_sample_count": len(features_by_sample),
            "model_fit_performed": False,
        },
        "samples": output_rows,
    }
    readiness = validate_power_loss_calibration_input(
        output, minimum_specimens=minimum_specimens
    )
    output["assembly"]["independent_specimen_count"] = readiness["independent_specimen_count"]
    output["assembly"]["feature_input_status"] = "READY_FOR_PHASE10_CALIBRATION"
    return output
