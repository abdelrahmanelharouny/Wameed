"""Traceable geometric measurements from binary defect-region masks.

This module deliberately reports image-space measurements unless an explicit,
validated pixel-to-millimetre calibration is supplied. Defect area is not
renamed as electrically inactive area and is never translated into power loss.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from skimage.measure import label
from skimage.morphology import skeletonize


@dataclass(frozen=True)
class PixelScale:
    """Physical pixel scale from a documented calibration artifact."""

    mm_per_pixel_x: float
    mm_per_pixel_y: float
    calibration_id: str
    source: str
    uncertainty_x_mm_per_pixel: float = 0.0
    uncertainty_y_mm_per_pixel: float = 0.0

    def __post_init__(self) -> None:
        values = (
            self.mm_per_pixel_x,
            self.mm_per_pixel_y,
            self.uncertainty_x_mm_per_pixel,
            self.uncertainty_y_mm_per_pixel,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("pixel scale and uncertainty values must be finite")
        if self.mm_per_pixel_x <= 0 or self.mm_per_pixel_y <= 0:
            raise ValueError("mm_per_pixel_x and mm_per_pixel_y must be positive")
        if self.uncertainty_x_mm_per_pixel < 0 or self.uncertainty_y_mm_per_pixel < 0:
            raise ValueError("pixel-scale uncertainties cannot be negative")
        if not self.calibration_id.strip():
            raise ValueError("calibration_id is required for physical measurements")
        if not self.source.strip():
            raise ValueError("calibration source is required for physical measurements")


def _validate_mask(mask: np.ndarray) -> np.ndarray:
    array = np.asarray(mask)
    if array.ndim != 2 or array.size == 0:
        raise ValueError("defect mask must be a non-empty two-dimensional array")
    if np.issubdtype(array.dtype, np.floating) and not np.isfinite(array).all():
        raise ValueError("defect mask contains non-finite values")
    return array > 0


def _exposed_edges(binary: np.ndarray) -> tuple[int, int]:
    """Return horizontal- and vertical-oriented exposed pixel-edge counts."""
    horizontal_edges = int(np.count_nonzero(binary[0, :]))
    horizontal_edges += int(np.count_nonzero(binary[-1, :]))
    horizontal_edges += int(np.count_nonzero(binary[1:, :] != binary[:-1, :]))

    vertical_edges = int(np.count_nonzero(binary[:, 0]))
    vertical_edges += int(np.count_nonzero(binary[:, -1]))
    vertical_edges += int(np.count_nonzero(binary[:, 1:] != binary[:, :-1]))
    return horizontal_edges, vertical_edges


def _skeleton_length(
    skeleton: np.ndarray,
    *,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> float:
    """Sum each 8-neighbour skeleton edge once, with anisotropic pixel spacing."""
    horizontal = np.count_nonzero(skeleton[:, :-1] & skeleton[:, 1:])
    vertical = np.count_nonzero(skeleton[:-1, :] & skeleton[1:, :])
    diagonal_down_right = np.count_nonzero(
        skeleton[:-1, :-1] & skeleton[1:, 1:]
    )
    diagonal_down_left = np.count_nonzero(
        skeleton[:-1, 1:] & skeleton[1:, :-1]
    )
    return float(
        horizontal * scale_x
        + vertical * scale_y
        + diagonal_down_right * math.hypot(scale_x, scale_y)
        + diagonal_down_left * math.hypot(scale_x, scale_y)
    )


def geometry_metrics(
    defect_mask: np.ndarray,
    *,
    pixel_scale: PixelScale | None = None,
) -> dict:
    """Measure a single binary defect-region mask.

    Bboxes use [x_min, y_min, x_max_exclusive, y_max_exclusive]. Centroids use
    pixel-centre coordinates. Physical units are omitted unless pixel_scale is
    supplied from an identified calibration artifact.
    """
    binary = _validate_mask(defect_mask)
    height, width = binary.shape
    area_pixels = int(np.count_nonzero(binary))
    horizontal_edges, vertical_edges = _exposed_edges(binary)
    perimeter_pixels = horizontal_edges + vertical_edges
    skeleton = skeletonize(binary)
    skeleton_length_pixels = _skeleton_length(skeleton)
    labels = label(binary, connectivity=2)
    component_ids = range(1, int(labels.max()) + 1)
    components = []
    for component_id in component_ids:
        rows, columns = np.where(labels == component_id)
        if not len(rows):
            continue
        x_min, x_max = int(columns.min()), int(columns.max()) + 1
        y_min, y_max = int(rows.min()), int(rows.max()) + 1
        components.append({
            "component_id": int(component_id),
            "area_pixels": int(len(rows)),
            "bbox_xyxy": [x_min, y_min, x_max, y_max],
            "centroid_xy_pixels": [
                float(columns.mean() + 0.5),
                float(rows.mean() + 0.5),
            ],
        })
    components.sort(key=lambda item: (-item["area_pixels"], item["component_id"]))

    centroid = None
    if area_pixels:
        rows, columns = np.where(binary)
        centroid = [float(columns.mean() + 0.5), float(rows.mean() + 0.5)]
    bbox = None
    if area_pixels:
        rows, columns = np.where(binary)
        bbox = [
            int(columns.min()),
            int(rows.min()),
            int(columns.max()) + 1,
            int(rows.max()) + 1,
        ]

    result = {
        "schema_version": "wameed.geometry-mask-metrics.v1",
        "measurement_semantics": "segmented_defect_region; not electrical_inactive_area",
        "image_shape_hw": [int(height), int(width)],
        "total_pixels": int(height * width),
        "defect_area_pixels": area_pixels,
        "defect_area_fraction": float(area_pixels / (height * width)),
        "perimeter_pixels_4_connected": int(perimeter_pixels),
        "skeleton_length_pixels_8_connected": skeleton_length_pixels,
        "connected_component_count": int(len(components)),
        "bbox_xyxy_pixels": bbox,
        "centroid_xy_pixels": centroid,
        "components": components,
        "physical_measurements_available": pixel_scale is not None,
        "area_mm2": None,
        "area_mm2_uncertainty": None,
        "perimeter_mm": None,
        "skeleton_length_mm": None,
        "centroid_xy_mm": None,
        "pixel_scale": asdict(pixel_scale) if pixel_scale is not None else None,
        "interpretation_limit": (
            "A segmented visual defect region is not proof of electrical isolation, "
            "inactive cell area, or power loss."
        ),
    }

    if pixel_scale is not None:
        scale_x = pixel_scale.mm_per_pixel_x
        scale_y = pixel_scale.mm_per_pixel_y
        area_mm2 = area_pixels * scale_x * scale_y
        relative_area_uncertainty = math.hypot(
            pixel_scale.uncertainty_x_mm_per_pixel / scale_x,
            pixel_scale.uncertainty_y_mm_per_pixel / scale_y,
        )
        result.update({
            "area_mm2": float(area_mm2),
            "area_mm2_uncertainty": float(area_mm2 * relative_area_uncertainty),
            "perimeter_mm": float(
                horizontal_edges * scale_x + vertical_edges * scale_y
            ),
            "skeleton_length_mm": _skeleton_length(
                skeleton, scale_x=scale_x, scale_y=scale_y
            ),
            "centroid_xy_mm": (
                [
                    float(centroid[0] * scale_x),
                    float(centroid[1] * scale_y),
                ]
                if centroid is not None else None
            ),
        })
    return result
