from __future__ import annotations

import numpy as np
import pytest

from wameed.geometry import PixelScale, geometry_metrics


def test_geometry_metrics_reports_pixel_area_fraction_and_components():
    mask = np.zeros((10, 12), dtype=np.uint8)
    mask[1:4, 2:6] = 255
    mask[6:8, 9:11] = 255
    result = geometry_metrics(mask)
    assert result["defect_area_pixels"] == 16
    assert result["defect_area_fraction"] == pytest.approx(16 / 120)
    assert result["connected_component_count"] == 2
    assert result["bbox_xyxy_pixels"] == [2, 1, 11, 8]
    assert result["physical_measurements_available"] is False
    assert result["area_mm2"] is None
    assert result["measurement_semantics"] == "segmented_defect_region; not electrical_inactive_area"


def test_geometry_metrics_uses_anisotropic_calibration_and_uncertainty():
    mask = np.zeros((8, 9), dtype=np.uint8)
    mask[2:6, 2:7] = 1
    scale = PixelScale(
        mm_per_pixel_x=0.1,
        mm_per_pixel_y=0.2,
        calibration_id="checkerboard-session-001",
        source="calibration-record.json",
        uncertainty_x_mm_per_pixel=0.001,
        uncertainty_y_mm_per_pixel=0.002,
    )
    result = geometry_metrics(mask, pixel_scale=scale)
    assert result["defect_area_pixels"] == 20
    assert result["area_mm2"] == pytest.approx(0.4)
    assert result["perimeter_mm"] == pytest.approx(2.6)
    assert result["area_mm2_uncertainty"] > 0
    assert result["centroid_xy_mm"] == pytest.approx([0.45, 0.8])


def test_geometry_metrics_empty_mask_is_well_defined():
    result = geometry_metrics(np.zeros((5, 7), dtype=np.uint8))
    assert result["defect_area_pixels"] == 0
    assert result["connected_component_count"] == 0
    assert result["bbox_xyxy_pixels"] is None
    assert result["centroid_xy_pixels"] is None
    assert result["skeleton_length_pixels_8_connected"] == 0.0


def test_pixel_scale_rejects_nonphysical_or_untraceable_values():
    with pytest.raises(ValueError, match="must be positive"):
        PixelScale(0.0, 0.2, "cal-1", "record")
    with pytest.raises(ValueError, match="calibration_id"):
        PixelScale(0.1, 0.2, " ", "record")
    with pytest.raises(ValueError, match="uncertainties"):
        PixelScale(0.1, 0.2, "cal-1", "record", uncertainty_x_mm_per_pixel=-0.1)


def test_geometry_metrics_rejects_invalid_mask_shapes_and_values():
    with pytest.raises(ValueError, match="two-dimensional"):
        geometry_metrics(np.zeros((4, 4, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="non-finite"):
        geometry_metrics(np.array([[0.0, np.nan]], dtype=np.float32))
