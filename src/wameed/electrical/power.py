"""Measured electrical power comparisons with strict provenance matching.

The result is output power V*I under the supplied protocol, not Pmax unless
maximum-power-point measurement is independently documented.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ElectricalMeasurement:
    measurement_id: str
    specimen_id: str
    condition_id: str
    protocol_id: str
    instrument_calibration_id: str
    timestamp_utc: str
    voltage_v: float
    current_a: float
    voltage_uncertainty_v: float
    current_uncertainty_a: float

    def __post_init__(self) -> None:
        required = {
            "measurement_id": self.measurement_id,
            "specimen_id": self.specimen_id,
            "condition_id": self.condition_id,
            "protocol_id": self.protocol_id,
            "instrument_calibration_id": self.instrument_calibration_id,
        }
        for field_name, value in required.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required")
        numeric = (
            self.voltage_v, self.current_a,
            self.voltage_uncertainty_v, self.current_uncertainty_a,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise ValueError("electrical values and uncertainties must be finite")
        if self.voltage_v < 0 or self.current_a < 0:
            raise ValueError("voltage and current must be non-negative")
        if self.voltage_uncertainty_v < 0 or self.current_uncertainty_a < 0:
            raise ValueError("measurement uncertainties must be non-negative")
        try:
            parsed = datetime.fromisoformat(self.timestamp_utc.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("timestamp_utc must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise ValueError("timestamp_utc must include a UTC offset or Z suffix")


def _power_record(measurement: ElectricalMeasurement) -> dict:
    power_w = measurement.voltage_v * measurement.current_a
    uncertainty_w = math.hypot(
        measurement.current_a * measurement.voltage_uncertainty_v,
        measurement.voltage_v * measurement.current_uncertainty_a,
    )
    return {
        "measurement_id": measurement.measurement_id,
        "specimen_id": measurement.specimen_id,
        "condition_id": measurement.condition_id,
        "protocol_id": measurement.protocol_id,
        "instrument_calibration_id": measurement.instrument_calibration_id,
        "timestamp_utc": measurement.timestamp_utc,
        "voltage_v": measurement.voltage_v,
        "current_a": measurement.current_a,
        "output_power_w": power_w,
        "output_power_uncertainty_w": uncertainty_w,
        "power_semantics": "measured_protocol_output_power_V_times_I_not_assumed_Pmax",
    }


def compare_measured_power(
    reference: ElectricalMeasurement,
    observed: ElectricalMeasurement,
) -> dict:
    """Compare two measured operating points only when provenance is comparable."""
    if reference.measurement_id == observed.measurement_id:
        raise ValueError(
            "reference and observed measurements must have distinct measurement_id values"
        )
    mismatches = [
        field_name for field_name in (
            "specimen_id", "condition_id", "protocol_id", "instrument_calibration_id"
        )
        if getattr(reference, field_name) != getattr(observed, field_name)
    ]
    if mismatches:
        raise ValueError(
            "measurements are not comparable; mismatched provenance fields: "
            + ", ".join(mismatches)
        )

    ref = _power_record(reference)
    obs = _power_record(observed)
    delta_w = ref["output_power_w"] - obs["output_power_w"]
    delta_uncertainty = math.hypot(
        ref["output_power_uncertainty_w"], obs["output_power_uncertainty_w"]
    )
    reference_power = ref["output_power_w"]
    if reference_power <= 0:
        percentage = None
        percentage_uncertainty = None
        percentage_status = "NOT_ESTIMABLE_ZERO_REFERENCE_POWER"
    else:
        percentage = 100.0 * delta_w / reference_power
        derivative_reference = 100.0 * obs["output_power_w"] / (reference_power ** 2)
        derivative_observed = -100.0 / reference_power
        percentage_uncertainty = math.hypot(
            derivative_reference * ref["output_power_uncertainty_w"],
            derivative_observed * obs["output_power_uncertainty_w"],
        )
        percentage_status = "COMPARABLE_MEASURED_OPERATING_POINTS"

    return {
        "schema_version": "wameed.measured-power-comparison.v1",
        "status": "MEASURED_COMPARABLE",
        "reference": ref,
        "observed": obs,
        "reference_minus_observed_output_power_w": delta_w,
        "difference_uncertainty_w": delta_uncertainty,
        "reference_relative_output_power_difference_pct": percentage,
        "percentage_uncertainty_pct": percentage_uncertainty,
        "percentage_status": percentage_status,
        "uncertainty_assumption": "independent first-order propagation; covariance unavailable",
        "not_a_claim": [
            "Not Pmax unless the protocol explicitly measured maximum power.",
            "Not a visual-model power-loss estimate.",
            "Does not generalize beyond the matched specimen, condition and protocol.",
        ],
    }
