from __future__ import annotations

import pytest

from wameed.electrical.power import ElectricalMeasurement, compare_measured_power


def point(
    measurement_id: str,
    *,
    voltage: float,
    current: float,
    specimen: str = "cell-001",
    condition: str = "dark-25C-protocol-A",
    protocol: str = "EL-excitation-measurement-v1",
    calibration: str = "dmm-cal-2026-01",
) -> ElectricalMeasurement:
    return ElectricalMeasurement(
        measurement_id=measurement_id,
        specimen_id=specimen,
        condition_id=condition,
        protocol_id=protocol,
        instrument_calibration_id=calibration,
        timestamp_utc="2026-12-18T10:00:00Z",
        voltage_v=voltage,
        current_a=current,
        voltage_uncertainty_v=0.01,
        current_uncertainty_a=0.02,
    )


def test_measured_power_is_voltage_times_current_with_uncertainty():
    result = compare_measured_power(
        point("ref", voltage=10.0, current=2.0),
        point("obs", voltage=9.0, current=1.8),
    )
    assert result["status"] == "MEASURED_COMPARABLE"
    assert result["reference"]["output_power_w"] == pytest.approx(20.0)
    assert result["observed"]["output_power_w"] == pytest.approx(16.2)
    assert result["reference_minus_observed_output_power_w"] == pytest.approx(3.8)
    assert result["reference_relative_output_power_difference_pct"] == pytest.approx(19.0)
    assert result["difference_uncertainty_w"] > 0
    assert result["percentage_uncertainty_pct"] > 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("specimen", "cell-002"),
        ("condition", "different-condition"),
        ("protocol", "different-protocol"),
        ("calibration", "different-calibration"),
    ],
)
def test_comparison_rejects_mismatched_measurement_provenance(field, value):
    with pytest.raises(ValueError, match="not comparable"):
        compare_measured_power(
            point("ref", voltage=10.0, current=2.0),
            point("obs", voltage=9.0, current=1.8, **{field: value}),
        )


def test_measurement_rejects_timezone_naive_timestamp():
    with pytest.raises(ValueError, match="UTC offset"):
        ElectricalMeasurement(
            measurement_id="m1",
            specimen_id="cell-001",
            condition_id="condition-a",
            protocol_id="protocol-a",
            instrument_calibration_id="cal-a",
            timestamp_utc="2026-12-18T10:00:00",
            voltage_v=1.0,
            current_a=1.0,
            voltage_uncertainty_v=0.0,
            current_uncertainty_a=0.0,
        )
