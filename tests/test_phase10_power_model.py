from __future__ import annotations

import numpy as np
import pytest

from wameed.electrical.power_model import (
    PowerCalibrationError,
    fit_power_loss_calibration,
    predict_power_loss,
)


def _manifest(specimen_count=12):
    rng = np.random.default_rng(11)
    coefficients = np.asarray([1.2, 0.4, 2.0, 1.5, 0.3])
    rows = []
    for index in range(specimen_count):
        values = rng.uniform(0.01, 0.20, size=5)
        features = {
            "defect_area_fraction": float(values[0]),
            "crack_length_mm_per_cell_diagonal": float(values[1] * 10),
            "interrupted_finger_fraction": float(values[2]),
            "disconnected_finger_fraction": float(values[3]),
            "busbar_discontinuity_count": float(values[4] * 5),
        }
        scaled = np.asarray([
            features["defect_area_fraction"] / 0.10,
            features["crack_length_mm_per_cell_diagonal"],
            features["interrupted_finger_fraction"] / 0.10,
            features["disconnected_finger_fraction"] / 0.10,
            features["busbar_discontinuity_count"],
        ])
        loss_pct = float(scaled @ coefficients)
        reference = 5.0
        observed = reference * (1.0 - loss_pct / 100.0)
        rows.append({
            "specimen_id": f"cell-{index:02d}",
            "measurement_id": f"state-{index:02d}",
            "reference_power_w": reference,
            "observed_power_w": observed,
            "reference_uncertainty_w": 0.005,
            "observed_uncertainty_w": 0.005,
            "reference_protocol_id": "HALOGEN-TEST-V1",
            "observed_protocol_id": "HALOGEN-TEST-V1",
            "reference_condition_id": "STC-25C-1000W-M2",
            "observed_condition_id": "STC-25C-1000W-M2",
            "reference_instrument_calibration_id": "POWER-METER-CAL-01",
            "observed_instrument_calibration_id": "POWER-METER-CAL-01",
            "features": features,
        })
    return {
        "schema_version": "wameed.power-loss-calibration-input.v1",
        "samples": rows,
    }


def test_power_model_uses_specimen_disjoint_calibration_and_test():
    report = fit_power_loss_calibration(_manifest(), seed=5)
    assert report["split"]["specimen_disjoint"] is True
    assert set(report["split"]["train_specimen_ids"]).isdisjoint(
        report["split"]["test_specimen_ids"]
    )
    assert report["scientific_scope"]["held_out_specimens_used_for_model_fit"] is False
    assert report["metrics"]["independent_specimen_test"]["mae_percentage_points"] < 0.05
    assert report["model"]["model_type"] == "nonnegative_linear_visual_feature_calibration"


def test_power_model_rejects_two_cell_supsi_like_data_for_supervised_fit():
    with pytest.raises(PowerCalibrationError, match="independent physical specimens"):
        fit_power_loss_calibration(_manifest(specimen_count=2))


def test_power_model_rejects_protocol_or_instrument_mismatch():
    manifest = _manifest()
    manifest["samples"][0]["observed_protocol_id"] = "OTHER"
    with pytest.raises(PowerCalibrationError, match="same protocol_id"):
        fit_power_loss_calibration(manifest)


def test_prediction_flags_out_of_training_domain_features():
    report = fit_power_loss_calibration(_manifest())
    prediction = predict_power_loss(
        report["model"],
        {
            "defect_area_fraction": 0.99,
            "crack_length_mm_per_cell_diagonal": 1.0,
            "interrupted_finger_fraction": 0.1,
            "disconnected_finger_fraction": 0.1,
            "busbar_discontinuity_count": 1,
        },
        protocol_id="HALOGEN-TEST-V1",
        instrument_calibration_id="POWER-METER-CAL-01",
        condition_id="STC-25C-1000W-M2",
    )
    assert prediction["out_of_calibration_domain"] is True
    assert "defect_area_fraction" in prediction["out_of_domain_features"]


def test_power_model_rejects_reference_observed_condition_mismatch():
    manifest = _manifest()
    manifest["samples"][0]["observed_condition_id"] = "DIFFERENT-IRRADIANCE"
    with pytest.raises(PowerCalibrationError, match="same condition_id"):
        fit_power_loss_calibration(manifest)


@pytest.mark.parametrize(
    ("metadata", "message"),
    [
        (
            {"protocol_id": "OTHER", "instrument_calibration_id": "POWER-METER-CAL-01",
             "condition_id": "STC-25C-1000W-M2"},
            "protocol_id does not match",
        ),
        (
            {"protocol_id": "HALOGEN-TEST-V1", "instrument_calibration_id": "OTHER",
             "condition_id": "STC-25C-1000W-M2"},
            "instrument_calibration_id does not match",
        ),
        (
            {"protocol_id": "HALOGEN-TEST-V1", "instrument_calibration_id": "POWER-METER-CAL-01",
             "condition_id": "ALT-IRRADIANCE"},
            "condition_id does not match",
        ),
    ],
)
def test_power_loss_prediction_requires_calibrated_measurement_context(metadata, message):
    report = fit_power_loss_calibration(_manifest())
    with pytest.raises(PowerCalibrationError, match=message):
        predict_power_loss(
            report["model"],
            {
                "defect_area_fraction": 0.1,
                "crack_length_mm_per_cell_diagonal": 0.2,
                "interrupted_finger_fraction": 0.1,
                "disconnected_finger_fraction": 0.1,
                "busbar_discontinuity_count": 0.1,
            },
            **metadata,
        )


def test_power_model_rejects_mixed_conditions_across_specimens():
    manifest = _manifest()
    manifest["samples"][0]["reference_condition_id"] = "ALT-CONDITION"
    manifest["samples"][0]["observed_condition_id"] = "ALT-CONDITION"
    with pytest.raises(PowerCalibrationError, match="one identical measurement condition"):
        fit_power_loss_calibration(manifest)


def test_repeated_measurements_do_not_increase_one_specimens_total_fit_weight():
    manifest = _manifest(specimen_count=12)
    baseline = fit_power_loss_calibration(manifest, seed=5)
    specimen_to_repeat = baseline["split"]["train_specimen_ids"][0]
    original = next(
        row for row in manifest["samples"] if row["specimen_id"] == specimen_to_repeat
    )
    repeated = dict(original)
    repeated["measurement_id"] = original["measurement_id"] + "-repeat"
    manifest["samples"].append(repeated)

    repeated_fit = fit_power_loss_calibration(manifest, seed=5)
    assert repeated_fit["model"]["specimen_balanced_uncertainty_weighting"] is True
    for feature_name, coefficient in baseline["model"]["coefficients"].items():
        assert repeated_fit["model"]["coefficients"][feature_name] == pytest.approx(
            coefficient, abs=1e-8
        )
    assert repeated_fit["metrics"]["independent_specimen_test"]["independent_specimen_count"] == len(
        baseline["split"]["test_specimen_ids"]
    )
