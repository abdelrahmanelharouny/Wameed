from __future__ import annotations

import pytest

from wameed.electrical.power_model import (
    PowerCalibrationError, fit_power_loss_calibration, validate_power_loss_calibration_input,
)


def _manifest():
    from numpy.random import default_rng

    rng = default_rng(11)
    coefficients = [1.2, 0.4, 2.0, 1.5, 0.3]
    rows = []
    for index in range(12):
        values = rng.uniform(0.01, 0.20, size=5)
        features = {
            "defect_area_fraction": float(values[0]),
            "crack_length_mm_per_cell_diagonal": float(values[1] * 10),
            "interrupted_finger_fraction": float(values[2]),
            "disconnected_finger_fraction": float(values[3]),
            "busbar_discontinuity_count": float(values[4] * 5),
        }
        scaled = [
            features["defect_area_fraction"] / 0.1,
            features["crack_length_mm_per_cell_diagonal"],
            features["interrupted_finger_fraction"] / 0.1,
            features["disconnected_finger_fraction"] / 0.1,
            features["busbar_discontinuity_count"],
        ]
        loss = sum(a * b for a, b in zip(coefficients, scaled))
        rows.append({
            "specimen_id": f"specimen-{index}",
            "measurement_id": f"state-{index}",
            "reference_power_w": 5.0,
            "observed_power_w": 5.0 * (1 - loss / 100),
            "reference_uncertainty_w": 0.005,
            "observed_uncertainty_w": 0.005,
            "reference_protocol_id": "PROTO-A",
            "observed_protocol_id": "PROTO-A",
            "reference_condition_id": "STC-25C-1000W-M2",
            "observed_condition_id": "STC-25C-1000W-M2",
            "reference_instrument_calibration_id": "CAL-A",
            "observed_instrument_calibration_id": "CAL-A",
            "features": features,
        })
    return {"schema_version": "wameed.power-loss-calibration-input.v1", "samples": rows}


def test_power_calibration_rejects_mixed_protocols_and_instruments():
    data = _manifest()
    data["samples"][0]["reference_protocol_id"] = "PROTO-B"
    data["samples"][0]["observed_protocol_id"] = "PROTO-B"
    with pytest.raises(PowerCalibrationError, match="one identical measurement protocol"):
        fit_power_loss_calibration(data)

    data = _manifest()
    data["samples"][0]["reference_instrument_calibration_id"] = "CAL-B"
    data["samples"][0]["observed_instrument_calibration_id"] = "CAL-B"
    with pytest.raises(PowerCalibrationError, match="one identical instrument calibration"):
        fit_power_loss_calibration(data)


def test_power_calibration_rejects_too_low_minimum_specimen_count():
    with pytest.raises(PowerCalibrationError, match="at least seven"):
        fit_power_loss_calibration(_manifest(), minimum_specimens=6)


def test_power_preflight_validates_without_fitting_model():
    from wameed.electrical.power_model import validate_power_loss_calibration_input

    data = _manifest()
    report = validate_power_loss_calibration_input(data)
    assert report["status"] == "READY_FOR_CALIBRATION"
    assert report["independent_specimen_count"] == 12
    assert report["model_fit_performed"] is False
    assert report["held_out_validation_performed"] is False


def test_power_preflight_rejects_rank_deficient_feature_design():
    from wameed.electrical.power_model import validate_power_loss_calibration_input

    data = _manifest()
    for row in data["samples"]:
        for key in (
            "defect_area_fraction",
            "crack_length_mm_per_cell_diagonal",
            "interrupted_finger_fraction",
            "disconnected_finger_fraction",
            "busbar_discontinuity_count",
        ):
            row["features"][key] = 0.1
    with pytest.raises(PowerCalibrationError, match="rank-deficient"):
        validate_power_loss_calibration_input(data)


def test_power_input_preflight_rejects_different_measurement_conditions():
    data = _manifest()
    data["samples"][0]["observed_condition_id"] = "ALT-CONDITION"
    with pytest.raises(PowerCalibrationError, match="same condition_id"):
        validate_power_loss_calibration_input(data)


def test_power_preflight_rejects_mixed_conditions_across_specimens():
    from wameed.electrical.power_model import validate_power_loss_calibration_input

    data = _manifest()
    data["samples"][0]["reference_condition_id"] = "ALT-CONDITION"
    data["samples"][0]["observed_condition_id"] = "ALT-CONDITION"
    with pytest.raises(PowerCalibrationError, match="one identical measurement condition"):
        validate_power_loss_calibration_input(data)
