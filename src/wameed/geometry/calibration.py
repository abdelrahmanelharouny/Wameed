"""Traceable planar pixel-to-millimetre calibration and module coordinates."""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

from .metrics import geometry_metrics


class CalibrationError(ValueError):
    """Raised when a physical calibration cannot be trusted."""


@dataclass(frozen=True)
class CellGrid:
    """Rectangular module cell layout in the calibrated module-plane frame."""

    origin_x_mm: float
    origin_y_mm: float
    columns: int
    rows: int
    cell_width_mm: float
    cell_height_mm: float
    gap_x_mm: float = 0.0
    gap_y_mm: float = 0.0
    module_id: str = "module-unknown"

    def __post_init__(self) -> None:
        values = (
            self.origin_x_mm, self.origin_y_mm, self.cell_width_mm,
            self.cell_height_mm, self.gap_x_mm, self.gap_y_mm,
        )
        if not all(math.isfinite(value) for value in values):
            raise CalibrationError("cell-grid dimensions and origin must be finite")
        if self.columns < 1 or self.rows < 1:
            raise CalibrationError("cell-grid rows and columns must be positive")
        if self.cell_width_mm <= 0 or self.cell_height_mm <= 0:
            raise CalibrationError("cell dimensions must be positive")
        if self.gap_x_mm < 0 or self.gap_y_mm < 0:
            raise CalibrationError("cell gaps cannot be negative")
        if not self.module_id.strip():
            raise CalibrationError("module_id is required")


def _points(value, name: str, minimum: int = 4) -> np.ndarray:
    result = np.asarray(value, dtype=np.float64)
    if result.ndim != 2 or result.shape[1] != 2 or len(result) < minimum:
        raise CalibrationError(f"{name} must be an Nx2 array with at least {minimum} points")
    if not np.isfinite(result).all():
        raise CalibrationError(f"{name} contains non-finite coordinates")
    if len(np.unique(result, axis=0)) != len(result):
        raise CalibrationError(f"{name} contains duplicate points")
    if np.linalg.matrix_rank(result - result.mean(axis=0)) < 2:
        raise CalibrationError(f"{name} points are collinear or degenerate")
    return result


def _transform_points(homography: np.ndarray, points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    homogeneous = np.column_stack((points, np.ones(len(points))))
    mapped = homogeneous @ homography.T
    denominators = mapped[:, 2]
    if np.any(np.abs(denominators) < 1e-12):
        raise CalibrationError("homography maps a point to infinity")
    return mapped[:, :2] / denominators[:, None]


def fit_planar_calibration(
    pixel_points: list[list[float]] | np.ndarray,
    physical_points_mm: list[list[float]] | np.ndarray,
    *,
    check_pixel_points: list[list[float]] | np.ndarray,
    check_physical_points_mm: list[list[float]] | np.ndarray,
    image_shape_hw: tuple[int, int] | list[int],
    source_image_sha256: str,
    reference_description: str,
    coordinate_frame: str = "module_plane_mm",
    max_rms_error_mm: float = 0.50,
    max_check_error_mm: float = 0.75,
    target_uncertainty_mm: float = 0.0,
    distortion_correction_id: str | None = None,
) -> dict:
    """Fit a 2-D projective mapping from image pixels to a planar metric frame.

    Control points must come from a measured target or documented fiducials on
    the same plane as the cell/module. Do not use arbitrary cell edges as a
    scale reference unless their physical dimensions are independently known.
    """
    import cv2

    pixels = _points(pixel_points, "fit pixel_points")
    physical = _points(physical_points_mm, "fit physical_points_mm")
    check_pixels = _points(check_pixel_points, "check_pixel_points")
    check_physical = _points(check_physical_points_mm, "check_physical_points_mm")
    if pixels.shape != physical.shape:
        raise CalibrationError("fit pixel and physical point arrays must have identical shape")
    if check_pixels.shape != check_physical.shape:
        raise CalibrationError("check pixel and physical point arrays must have identical shape")
    try:
        height, width = (int(value) for value in image_shape_hw)
    except (TypeError, ValueError) as exc:
        raise CalibrationError("image_shape_hw must contain height and width") from exc
    if height < 2 or width < 2:
        raise CalibrationError("calibration image dimensions must be at least 2x2")
    for points, name in ((pixels, "fit pixel_points"), (check_pixels, "check_pixel_points")):
        if np.any(points[:, 0] < 0) or np.any(points[:, 0] > width):
            raise CalibrationError(f"{name} contains a point outside image width")
        if np.any(points[:, 1] < 0) or np.any(points[:, 1] > height):
            raise CalibrationError(f"{name} contains a point outside image height")
    if not isinstance(source_image_sha256, str) or len(source_image_sha256) != 64:
        raise CalibrationError("source_image_sha256 must be a 64-character SHA-256 hex digest")
    try:
        int(source_image_sha256, 16)
    except ValueError as exc:
        raise CalibrationError("source_image_sha256 must be hexadecimal") from exc
    if not reference_description.strip() or not coordinate_frame.strip():
        raise CalibrationError("reference_description and coordinate_frame are required")
    if not math.isfinite(max_rms_error_mm) or max_rms_error_mm <= 0:
        raise CalibrationError("max_rms_error_mm must be finite and positive")
    if not math.isfinite(max_check_error_mm) or max_check_error_mm <= 0:
        raise CalibrationError("max_check_error_mm must be finite and positive")
    if not math.isfinite(target_uncertainty_mm) or target_uncertainty_mm < 0:
        raise CalibrationError("target_uncertainty_mm must be finite and non-negative")

    matrix, inlier_mask = cv2.findHomography(
        pixels.astype(np.float64), physical.astype(np.float64), method=0
    )
    if matrix is None or not np.isfinite(matrix).all() or abs(float(np.linalg.det(matrix))) < 1e-12:
        raise CalibrationError("could not fit a non-degenerate pixel-to-mm homography")
    predicted = _transform_points(matrix, pixels)
    residuals = np.linalg.norm(predicted - physical, axis=1)
    rms = float(np.sqrt(np.mean(np.square(residuals))))
    maximum = float(np.max(residuals))
    check_predicted = _transform_points(matrix, check_pixels)
    check_residuals = np.linalg.norm(check_predicted - check_physical, axis=1)
    check_rms = float(np.sqrt(np.mean(np.square(check_residuals))))
    check_max = float(np.max(check_residuals))
    if rms > max_rms_error_mm:
        raise CalibrationError(
            f"calibration fit RMS error {rms:.4f} mm exceeds limit {max_rms_error_mm:.4f} mm"
        )
    if check_rms > max_rms_error_mm or check_max > max_check_error_mm:
        raise CalibrationError(
            "independent check-point error exceeds acceptance limits: "
            f"RMS={check_rms:.4f} mm, max={check_max:.4f} mm"
        )

    record = {
        "schema_version": "wameed.planar-calibration.v2",
        "calibration_method": "projective_homography_from_measured_planar_fiducials",
        "coordinate_frame": coordinate_frame,
        "pixel_coordinate_convention": (
            "origin at upper-left image edge; pixel centers at column+0.5,row+0.5"
        ),
        "image_shape_hw": [height, width],
        "source_image_sha256": source_image_sha256.lower(),
        "reference_description": reference_description,
        "distortion_correction_id": distortion_correction_id,
        "pixel_to_mm_homography": matrix.tolist(),
        "fit_control_points": {
            "pixel_xy": pixels.tolist(),
            "physical_xy_mm": physical.tolist(),
            "reprojection_errors_mm": residuals.tolist(),
            "max_reprojection_error_mm": maximum,
            "inlier_count": int(np.count_nonzero(inlier_mask)) if inlier_mask is not None else len(pixels),
        },
        "independent_check_points": {
            "pixel_xy": check_pixels.tolist(),
            "physical_xy_mm": check_physical.tolist(),
            "reprojection_errors_mm": check_residuals.tolist(),
        },
        "quality": {
            "fit_rms_reprojection_error_mm": rms,
            "independent_check_rms_error_mm": check_rms,
            "independent_check_max_error_mm": check_max,
            "acceptance_limit_rms_mm": max_rms_error_mm,
            "acceptance_limit_check_max_mm": max_check_error_mm,
            "independent_check_count": int(len(check_pixels)),
            "accepted": True,
        },
        "target_uncertainty_mm": target_uncertainty_mm,
    }
    digest_payload = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    record["calibration_id"] = "cal-" + hashlib.sha256(digest_payload).hexdigest()[:16]
    record["record_sha256"] = hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return record


def save_calibration(record: dict, output_path: str | Path) -> Path:
    """Atomically persist a calibration artifact after minimal schema checks."""
    if record.get("schema_version") != "wameed.planar-calibration.v2":
        raise CalibrationError("unsupported calibration artifact schema")
    digest = hashlib.sha256(
        json.dumps(
            {key: value for key, value in record.items() if key != "record_sha256"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    if record.get("record_sha256") != digest:
        raise CalibrationError("calibration artifact integrity digest is missing or invalid")
    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(
        json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, destination)
    return destination


def load_calibration(path: str | Path) -> dict:
    source = Path(path).expanduser().resolve()
    try:
        record = json.loads(source.read_text(encoding="utf-8"))
        matrix = np.asarray(record["pixel_to_mm_homography"], dtype=np.float64)
    except Exception as exc:
        raise CalibrationError(f"cannot read calibration artifact: {exc}") from exc
    if record.get("schema_version") != "wameed.planar-calibration.v2":
        raise CalibrationError("unsupported calibration artifact schema")
    if matrix.shape != (3, 3) or not np.isfinite(matrix).all():
        raise CalibrationError("calibration homography must be a finite 3x3 matrix")
    if not record.get("calibration_id") or not record.get("source_image_sha256"):
        raise CalibrationError("calibration artifact is missing traceability identifiers")
    if record.get("quality", {}).get("accepted") is not True:
        raise CalibrationError("calibration artifact has not passed acceptance")
    digest = hashlib.sha256(
        json.dumps(
            {key: value for key, value in record.items() if key != "record_sha256"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    if record.get("record_sha256") != digest:
        raise CalibrationError("calibration artifact integrity digest is invalid")
    return record


def map_xy_to_cell(x_mm: float, y_mm: float, grid: CellGrid) -> dict:
    """Map one module-plane coordinate to a row/column cell or inter-cell gap."""
    if not math.isfinite(x_mm) or not math.isfinite(y_mm):
        raise CalibrationError("module-plane coordinates must be finite")
    x = x_mm - grid.origin_x_mm
    y = y_mm - grid.origin_y_mm
    pitch_x = grid.cell_width_mm + grid.gap_x_mm
    pitch_y = grid.cell_height_mm + grid.gap_y_mm
    column = math.floor(x / pitch_x)
    row = math.floor(y / pitch_y)
    if column < 0 or row < 0 or column >= grid.columns or row >= grid.rows:
        return {"location_type": "outside_module", "module_id": grid.module_id}
    local_x = x - column * pitch_x
    local_y = y - row * pitch_y
    if local_x >= grid.cell_width_mm or local_y >= grid.cell_height_mm:
        return {
            "location_type": "inter_cell_gap",
            "module_id": grid.module_id,
            "row_index": int(row),
            "column_index": int(column),
        }
    return {
        "location_type": "cell",
        "module_id": grid.module_id,
        "cell_id": f"R{row + 1:02d}C{column + 1:02d}",
        "row_index": int(row),
        "column_index": int(column),
        "local_xy_mm": [float(local_x), float(local_y)],
    }



def _physical_skeleton_length(mask: np.ndarray, matrix: np.ndarray) -> float:
    from skimage.morphology import skeletonize

    skeleton = skeletonize(mask > 0)
    height, width = skeleton.shape
    total = 0.0
    for delta_y, delta_x in ((0, 1), (1, 0), (1, 1), (1, -1)):
        source_y0 = max(0, -delta_y)
        source_y1 = min(height, height - delta_y)
        source_x0 = max(0, -delta_x)
        source_x1 = min(width, width - delta_x)
        destination_y0 = source_y0 + delta_y
        destination_y1 = source_y1 + delta_y
        destination_x0 = source_x0 + delta_x
        destination_x1 = source_x1 + delta_x
        matches = (
            skeleton[source_y0:source_y1, source_x0:source_x1]
            & skeleton[destination_y0:destination_y1, destination_x0:destination_x1]
        )
        rows, columns = np.where(matches)
        if not len(rows):
            continue
        x0 = columns.astype(np.float64) + source_x0 + 0.5
        y0 = rows.astype(np.float64) + source_y0 + 0.5
        x1 = x0 + delta_x
        y1 = y0 + delta_y
        start = _transform_points(matrix, np.column_stack((x0, y0)))
        end = _transform_points(matrix, np.column_stack((x1, y1)))
        total += float(np.sum(np.linalg.norm(end - start, axis=1)))
    return total


def _physical_perimeter(mask: np.ndarray, matrix: np.ndarray) -> float:
    binary = mask > 0
    height, width = binary.shape
    up = np.zeros_like(binary)
    down = np.zeros_like(binary)
    left = np.zeros_like(binary)
    right = np.zeros_like(binary)
    up[1:] = binary[:-1]
    down[:-1] = binary[1:]
    left[:, 1:] = binary[:, :-1]
    right[:, :-1] = binary[:, 1:]
    exposed = (
        (binary & ~up, "top"),
        (binary & ~down, "bottom"),
        (binary & ~left, "left"),
        (binary & ~right, "right"),
    )
    total = 0.0
    for boundary, side in exposed:
        rows, columns = np.where(boundary)
        if not len(rows):
            continue
        x = columns.astype(np.float64)
        y = rows.astype(np.float64)
        if side == "top":
            starts, ends = np.column_stack((x, y)), np.column_stack((x + 1, y))
        elif side == "bottom":
            starts, ends = np.column_stack((x, y + 1)), np.column_stack((x + 1, y + 1))
        elif side == "left":
            starts, ends = np.column_stack((x, y)), np.column_stack((x, y + 1))
        else:
            starts, ends = np.column_stack((x + 1, y)), np.column_stack((x + 1, y + 1))
        mapped_starts = _transform_points(matrix, starts)
        mapped_ends = _transform_points(matrix, ends)
        total += float(np.sum(np.linalg.norm(mapped_ends - mapped_starts, axis=1)))
    return total


def calibrated_geometry_metrics(
    defect_mask: np.ndarray,
    calibration: dict,
    *,
    cell_grid: CellGrid | None = None,
) -> dict:
    """Add calibrated physical coordinates and planar area to mask geometry."""
    if calibration.get("schema_version") != "wameed.planar-calibration.v2":
        raise CalibrationError("unsupported calibration artifact schema")
    if calibration.get("quality", {}).get("accepted") is not True:
        raise CalibrationError("calibration has not passed independent check-point acceptance")
    matrix = np.asarray(calibration.get("pixel_to_mm_homography"), dtype=np.float64)
    if matrix.shape != (3, 3) or not np.isfinite(matrix).all():
        raise CalibrationError("calibration homography must be a finite 3x3 matrix")
    mask = np.asarray(defect_mask)
    base = geometry_metrics(mask)
    if list(mask.shape) != list(calibration.get("image_shape_hw", [])):
        raise CalibrationError("mask dimensions do not match the calibration image dimensions")

    centroid_mm = None
    if base["centroid_xy_pixels"] is not None:
        centroid_mm = _transform_points(
            matrix, np.asarray([base["centroid_xy_pixels"]], dtype=np.float64)
        )[0].tolist()
    bbox_mm = None
    if base["bbox_xyxy_pixels"] is not None:
        x0, y0, x1, y1 = base["bbox_xyxy_pixels"]
        corners = _transform_points(
            matrix,
            np.asarray([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float64),
        )
        bbox_mm = {
            "corners_xy_mm": corners.tolist(),
            "bounds_xyxy_mm": [
                float(corners[:, 0].min()), float(corners[:, 1].min()),
                float(corners[:, 0].max()), float(corners[:, 1].max()),
            ],
        }

    rows, columns = np.where(mask > 0)
    physical_area = 0.0
    for offset in range(0, len(rows), 50000):
        y = rows[offset:offset + 50000].astype(np.float64)
        x = columns[offset:offset + 50000].astype(np.float64)
        pixel_corners = np.stack((
            np.column_stack((x, y)),
            np.column_stack((x + 1, y)),
            np.column_stack((x + 1, y + 1)),
            np.column_stack((x, y + 1)),
        ), axis=1)
        mapped = _transform_points(matrix, pixel_corners.reshape(-1, 2)).reshape(-1, 4, 2)
        next_points = np.roll(mapped, -1, axis=1)
        cross = (
            mapped[:, :, 0] * next_points[:, :, 1]
            - next_points[:, :, 0] * mapped[:, :, 1]
        )
        physical_area += float(np.sum(np.abs(np.sum(cross, axis=1)) * 0.5))

    components = []
    for component in base["components"]:
        item = dict(component)
        item["centroid_xy_mm"] = _transform_points(
            matrix, np.asarray([item["centroid_xy_pixels"]], dtype=np.float64)
        )[0].tolist()
        x0, y0, x1, y1 = item["bbox_xyxy"]
        corners = _transform_points(
            matrix,
            np.asarray([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float64),
        )
        item["bbox_corners_xy_mm"] = corners.tolist()
        components.append(item)

    if cell_grid is not None:
        for component in components:
            component_centroid = component["centroid_xy_mm"]
            component["cell_assignment"] = map_xy_to_cell(
                float(component_centroid[0]),
                float(component_centroid[1]),
                cell_grid,
            )

    result = {
        **base,
        "physical_measurements_available": True,
        "calibration_id": calibration["calibration_id"],
        "coordinate_frame": calibration["coordinate_frame"],
        "centroid_xy_mm": centroid_mm,
        "bbox_xy_mm": bbox_mm,
        "defect_area_mm2_planar": physical_area,
        "perimeter_mm_planar": _physical_perimeter(mask, matrix),
        "skeleton_length_mm_planar": _physical_skeleton_length(mask, matrix),
        "calibration_quality": calibration["quality"],
        "target_uncertainty_mm": calibration.get("target_uncertainty_mm", 0.0),
        "components": components,
        "inactive_area_claim": False,
        "interpretation_limit": (
            "Calibrated visual defect geometry only. It is not proof of electrically "
            "inactive area, isolation, or power loss."
        ),
    }
    if cell_grid is not None and centroid_mm is not None:
        result["cell_assignment"] = map_xy_to_cell(
            float(centroid_mm[0]), float(centroid_mm[1]), cell_grid
        )
        result["cell_grid"] = asdict(cell_grid)
    return result
