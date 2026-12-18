from __future__ import annotations

import json

import numpy as np
import pytest

from wameed.geometry.calibration import (
    CalibrationError, CellGrid, calibrated_geometry_metrics,
    fit_planar_calibration, load_calibration, map_xy_to_cell, save_calibration,
)


def _calibration():
    return fit_planar_calibration(
        [[10, 10], [110, 10], [110, 110], [10, 110]],
        [[0, 0], [100, 0], [100, 100], [0, 100]],
        check_pixel_points=[[30, 30], [90, 30], [90, 90], [30, 90]],
        check_physical_points_mm=[[20, 20], [80, 20], [80, 80], [20, 80]],
        image_shape_hw=(128, 128),
        source_image_sha256="a" * 64,
        reference_description="100 mm calibrated fiducial square",
        max_rms_error_mm=0.01,
        max_check_error_mm=0.02,
    )


def test_planar_calibration_requires_independent_check_points():
    calibration = _calibration()
    assert calibration["quality"]["accepted"] is True
    assert calibration["quality"]["fit_rms_reprojection_error_mm"] < 1e-6
    assert calibration["quality"]["independent_check_rms_error_mm"] < 1e-6
    assert calibration["quality"]["independent_check_count"] == 4
    assert calibration["calibration_id"].startswith("cal-")


def test_calibration_rejects_insufficient_or_untraceable_control_points():
    with pytest.raises(CalibrationError, match="at least 4"):
        fit_planar_calibration(
            [[0, 0], [1, 0], [0, 1]],
            [[0, 0], [1, 0], [0, 1]],
            check_pixel_points=[[0, 0], [1, 0], [1, 1], [0, 1]],
            check_physical_points_mm=[[0, 0], [1, 0], [1, 1], [0, 1]],
            image_shape_hw=(10, 10),
            source_image_sha256="a" * 64,
            reference_description="target",
        )
    with pytest.raises(CalibrationError, match="SHA-256"):
        fit_planar_calibration(
            [[1, 1], [8, 1], [8, 8], [1, 8]],
            [[0, 0], [7, 0], [7, 7], [0, 7]],
            check_pixel_points=[[2, 2], [7, 2], [7, 7], [2, 7]],
            check_physical_points_mm=[[1, 1], [6, 1], [6, 6], [1, 6]],
            image_shape_hw=(10, 10),
            source_image_sha256="not-a-hash",
            reference_description="target",
        )


def test_independent_check_error_blocks_calibration_acceptance():
    with pytest.raises(CalibrationError, match="independent check-point error"):
        fit_planar_calibration(
            [[10, 10], [110, 10], [110, 110], [10, 110]],
            [[0, 0], [100, 0], [100, 100], [0, 100]],
            check_pixel_points=[[30, 30], [90, 30], [90, 90], [30, 90]],
            check_physical_points_mm=[[20, 20], [80, 20], [80, 80], [20, 95]],
            image_shape_hw=(128, 128),
            source_image_sha256="a" * 64,
            reference_description="target",
            max_rms_error_mm=0.01,
            max_check_error_mm=0.01,
        )


def test_calibrated_mask_geometry_reports_planar_area_and_cell_assignment():
    calibration = _calibration()
    mask = np.zeros((128, 128), dtype=np.uint8)
    mask[30:50, 30:50] = 255
    grid = CellGrid(0, 0, 2, 2, 45, 45, gap_x_mm=10, gap_y_mm=10, module_id="module-test")
    result = calibrated_geometry_metrics(mask, calibration, cell_grid=grid)
    assert result["physical_measurements_available"] is True
    assert result["calibration_id"] == calibration["calibration_id"]
    assert result["defect_area_mm2_planar"] == pytest.approx(400.0)
    assert result["perimeter_mm_planar"] == pytest.approx(80.0)
    assert result["skeleton_length_mm_planar"] > 0
    assert result["cell_assignment"]["location_type"] == "cell"
    assert result["inactive_area_claim"] is False


def test_calibration_save_load_detects_tampering(tmp_path):
    record = _calibration()
    path = save_calibration(record, tmp_path / "calibration.json")
    assert load_calibration(path)["calibration_id"] == record["calibration_id"]
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["pixel_to_mm_homography"][0][0] += 1.0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CalibrationError, match="integrity digest"):
        load_calibration(path)


def test_cell_grid_distinguishes_cell_gap_and_outside_module():
    grid = CellGrid(0, 0, 2, 1, 100, 100, gap_x_mm=5, module_id="M1")
    assert map_xy_to_cell(50, 50, grid)["cell_id"] == "R01C01"
    assert map_xy_to_cell(102, 50, grid)["location_type"] == "inter_cell_gap"
    assert map_xy_to_cell(300, 50, grid)["location_type"] == "outside_module"


def test_each_defect_component_gets_its_own_module_cell_assignment():
    calibration = _calibration()
    mask = np.zeros((128, 128), dtype=np.uint8)
    mask[30:50, 30:50] = 255
    mask[30:50, 80:100] = 255
    grid = CellGrid(
        origin_x_mm=0, origin_y_mm=0, columns=2, rows=1,
        cell_width_mm=45, cell_height_mm=45, gap_x_mm=10, gap_y_mm=0,
        module_id="module-components",
    )
    result = calibrated_geometry_metrics(mask, calibration, cell_grid=grid)
    assignments = [
        component["cell_assignment"]["cell_id"]
        for component in result["components"]
    ]
    assert assignments == ["R01C01", "R01C02"]
