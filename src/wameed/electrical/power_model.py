"""Specimen-disjoint, uncertainty-weighted non-negative visual power-loss calibration."""
from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path

import numpy as np

FEATURE_SCALES = {
    "defect_area_fraction": 0.10,
    "crack_length_mm_per_cell_diagonal": 1.0,
    "interrupted_finger_fraction": 0.10,
    "disconnected_finger_fraction": 0.10,
    "busbar_discontinuity_count": 1.0,
}
FEATURE_NAMES = tuple(FEATURE_SCALES)


class PowerCalibrationError(ValueError):
    """Raised when paired measurements cannot support independent calibration."""


def _load_rows(source: str | Path | dict) -> tuple[list[dict], dict]:
    if isinstance(source, dict):
        payload = source
    else:
        try:
            payload = json.loads(Path(source).expanduser().read_text(encoding="utf-8"))
        except Exception as exc:
            raise PowerCalibrationError(f"cannot read power calibration input: {exc}") from exc
    if payload.get("schema_version") != "wameed.power-loss-calibration-input.v1":
        raise PowerCalibrationError("unsupported power-loss calibration input schema")
    rows = payload.get("samples")
    if not isinstance(rows, list) or not rows:
        raise PowerCalibrationError("samples must be a non-empty list")
    return rows, payload


def _row_features(row: dict) -> np.ndarray:
    features = row.get("features")
    if not isinstance(features, dict):
        raise PowerCalibrationError("each paired observation needs a features object")
    values = []
    for name in FEATURE_NAMES:
        value = features.get(name)
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise PowerCalibrationError(f"feature {name} must be finite numeric data")
        if float(value) < 0:
            raise PowerCalibrationError(f"feature {name} cannot be negative")
        values.append(float(value))
    if values[0] > 1 or values[2] > 1 or values[3] > 1:
        raise PowerCalibrationError("area and interruption fractions must be within [0, 1]")
    return np.asarray(values, dtype=np.float64)


def _validate_records(rows: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str], list[str]]:
    features = []
    targets = []
    weights = []
    specimen_ids = []
    measurement_ids = []
    seen_pairs = set()
    for index, row in enumerate(rows):
        try:
            specimen = str(row["specimen_id"]).strip()
            measurement_id = str(row["measurement_id"]).strip()
            reference_power = float(row["reference_power_w"])
            observed_power = float(row["observed_power_w"])
            reference_uncertainty = float(row["reference_uncertainty_w"])
            observed_uncertainty = float(row["observed_uncertainty_w"])
            reference_protocol = str(row["reference_protocol_id"]).strip()
            observed_protocol = str(row["observed_protocol_id"]).strip()
            reference_condition = str(row["reference_condition_id"]).strip()
            observed_condition = str(row["observed_condition_id"]).strip()
            reference_calibration = str(row["reference_instrument_calibration_id"]).strip()
            observed_calibration = str(row["observed_instrument_calibration_id"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise PowerCalibrationError(f"invalid paired measurement at row {index}") from exc
        if not specimen or not measurement_id:
            raise PowerCalibrationError("specimen_id and measurement_id are required")
        pair_key = (specimen, measurement_id)
        if pair_key in seen_pairs:
            raise PowerCalibrationError(f"duplicate specimen/measurement pair: {pair_key}")
        seen_pairs.add(pair_key)
        if not all(math.isfinite(value) for value in (
            reference_power, observed_power, reference_uncertainty, observed_uncertainty
        )):
            raise PowerCalibrationError(f"non-finite electrical measurement at row {index}")
        if reference_power <= 0 or observed_power <= 0:
            raise PowerCalibrationError("reference and observed powers must be positive")
        if reference_uncertainty < 0 or observed_uncertainty < 0:
            raise PowerCalibrationError("measurement uncertainties cannot be negative")
        if not reference_protocol or reference_protocol != observed_protocol:
            raise PowerCalibrationError(
                "reference and observed measurements must share the same protocol_id"
            )
        if not reference_condition or reference_condition != observed_condition:
            raise PowerCalibrationError(
                "reference and observed measurements must share the same condition_id"
            )
        if not reference_calibration or reference_calibration != observed_calibration:
            raise PowerCalibrationError(
                "reference and observed measurements must share instrument calibration"
            )
        vector = _row_features(row)
        loss_pct = 100.0 * (reference_power - observed_power) / reference_power
        loss_uncertainty_pct = 100.0 * math.sqrt(
            (observed_uncertainty / reference_power) ** 2
            + (
                observed_power * reference_uncertainty / (reference_power**2)
            ) ** 2
        )
        features.append(vector)
        targets.append(loss_pct)
        weights.append(1.0 / max(loss_uncertainty_pct, 0.05) ** 2)
        specimen_ids.append(specimen)
        measurement_ids.append(measurement_id)
    return (
        np.asarray(features, dtype=np.float64),
        np.asarray(targets, dtype=np.float64),
        np.asarray(weights, dtype=np.float64),
        specimen_ids,
        measurement_ids,
    )


def _regression_metrics(observed: np.ndarray, predicted: np.ndarray) -> dict:
    residual = observed - predicted
    mae = float(np.mean(np.abs(residual)))
    rmse = float(np.sqrt(np.mean(np.square(residual))))
    denominator = float(np.sum(np.square(observed - np.mean(observed))))
    r2 = (
        float(1.0 - np.sum(np.square(residual)) / denominator)
        if denominator > 1e-12 else None
    )
    return {"mae_percentage_points": mae, "rmse_percentage_points": rmse, "r2": r2}


def _specimen_balanced_regression_metrics(
    observed: np.ndarray,
    predicted: np.ndarray,
    specimen_ids: np.ndarray,
) -> dict:
    """Evaluate after averaging repeated observations within each specimen."""
    unique_specimens = sorted(set(str(value) for value in specimen_ids))
    specimen_observed = []
    specimen_predicted = []
    for specimen in unique_specimens:
        selected = specimen_ids == specimen
        specimen_observed.append(float(np.mean(observed[selected])))
        specimen_predicted.append(float(np.mean(predicted[selected])))
    return {
        **_regression_metrics(
            np.asarray(specimen_observed, dtype=np.float64),
            np.asarray(specimen_predicted, dtype=np.float64),
        ),
        "independent_specimen_count": len(unique_specimens),
        "aggregation": "mean of repeated paired measurements within each physical specimen",
    }


def fit_power_loss_calibration(
    source: str | Path | dict,
    *,
    seed: int = 42,
    test_fraction: float = 0.25,
    minimum_specimens: int = 8,
) -> dict:
    """Fit a non-negative linear feature model and evaluate held-out specimens once.

    Each input row is a paired reference/damaged measurement for one physical
    specimen under the same protocol, condition and instrument calibration. Repeated
    rows are uncertainty-weighted within each specimen, then normalized so each
    physical specimen contributes equal total fitting weight. The test split
    is by specimen_id, never by measurement row. This is calibration within the
    supplied measurement domain, not external field generalization.
    """
    from scipy.optimize import nnls

    rows, payload = _load_rows(source)
    if minimum_specimens < 7:
        raise PowerCalibrationError("minimum_specimens must be at least seven")
    if not 0.15 <= test_fraction <= 0.40:
        raise PowerCalibrationError("test_fraction must be between 0.15 and 0.40")
    features, targets, weights, specimen_ids, measurement_ids = _validate_records(rows)
    protocol_ids = {str(row["reference_protocol_id"]).strip() for row in rows}
    instrument_ids = {
        str(row["reference_instrument_calibration_id"]).strip() for row in rows
    }
    condition_ids = {str(row["reference_condition_id"]).strip() for row in rows}
    if len(protocol_ids) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical measurement protocol"
        )
    if len(instrument_ids) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical instrument calibration"
        )
    if len(condition_ids) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical measurement condition"
        )
    specimens = sorted(set(specimen_ids))
    if len(specimens) < minimum_specimens:
        raise PowerCalibrationError(
            f"at least {minimum_specimens} independent physical specimens are required; "
            f"found {len(specimens)}. Sequential states from one cell do not count as new specimens."
        )

    rng = random.Random(seed)
    shuffled = specimens.copy()
    rng.shuffle(shuffled)
    n_test = max(2, int(round(len(shuffled) * test_fraction)))
    n_test = min(n_test, len(shuffled) - 5)
    test_specimens = sorted(shuffled[:n_test])
    train_specimens = sorted(shuffled[n_test:])
    if len(train_specimens) < 5 or len(test_specimens) < 2:
        raise PowerCalibrationError("split needs at least five train and two test specimens")
    train_mask = np.asarray([specimen in set(train_specimens) for specimen in specimen_ids])
    test_mask = ~train_mask
    if not train_mask.any() or not test_mask.any():
        raise PowerCalibrationError("specimen-wise calibration split is empty")
    if set(np.asarray(specimen_ids)[train_mask]) & set(np.asarray(specimen_ids)[test_mask]):
        raise PowerCalibrationError("specimen leakage detected across calibration and test")

    scales = np.asarray([FEATURE_SCALES[name] for name in FEATURE_NAMES], dtype=np.float64)
    x_train = features[train_mask] / scales
    y_train = targets[train_mask]
    train_specimen_rows = np.asarray(specimen_ids, dtype=object)[train_mask]
    raw_train_weights = weights[train_mask]
    specimen_weight_sums = {
        specimen: float(raw_train_weights[train_specimen_rows == specimen].sum())
        for specimen in train_specimens
    }
    balanced_train_weights = np.asarray([
        raw_weight / specimen_weight_sums[specimen]
        for specimen, raw_weight in zip(train_specimen_rows, raw_train_weights)
    ], dtype=np.float64)
    sample_weights = np.sqrt(balanced_train_weights)

    specimen_feature_means = np.stack([
        features[train_mask][train_specimen_rows == specimen].mean(axis=0) / scales
        for specimen in train_specimens
    ])
    if np.linalg.matrix_rank(specimen_feature_means) < len(FEATURE_NAMES):
        raise PowerCalibrationError(
            "specimen-level training feature matrix is rank-deficient; collect "
            "independent specimen variation across the declared visual features."
        )
    coefficients, weighted_residual_norm = nnls(
        x_train * sample_weights[:, None],
        y_train * sample_weights,
    )
    x_test = features[test_mask] / scales
    y_test = targets[test_mask]
    test_specimen_rows = np.asarray(specimen_ids, dtype=object)[test_mask]
    y_pred = x_test @ coefficients
    test_metrics = _regression_metrics(y_test, y_pred)
    balanced_test_metrics = _specimen_balanced_regression_metrics(
        y_test, y_pred, test_specimen_rows
    )
    train_prediction = x_train @ coefficients
    train_metrics = _regression_metrics(y_train, train_prediction)
    balanced_train_metrics = _specimen_balanced_regression_metrics(
        y_train, train_prediction, train_specimen_rows
    )

    train_ranges = {}
    out_of_domain = np.zeros(len(x_test), dtype=bool)
    for index, name in enumerate(FEATURE_NAMES):
        low = float(np.min(features[train_mask, index]))
        high = float(np.max(features[train_mask, index]))
        train_ranges[name] = {"minimum": low, "maximum": high, "unit_scale": FEATURE_SCALES[name]}
        out_of_domain |= (features[test_mask, index] < low) | (features[test_mask, index] > high)

    split_record = {
        "seed": seed,
        "train_specimen_ids": train_specimens,
        "test_specimen_ids": test_specimens,
        "train_measurement_count": int(np.count_nonzero(train_mask)),
        "test_measurement_count": int(np.count_nonzero(test_mask)),
        "specimen_disjoint": True,
    }
    split_bytes = json.dumps(split_record, sort_keys=True, separators=(",", ":")).encode()
    model = {
        "schema_version": "wameed.power-loss-calibration-model.v1",
        "model_type": "nonnegative_linear_visual_feature_calibration",
        "feature_names": list(FEATURE_NAMES),
        "feature_scales": FEATURE_SCALES,
        "coefficients": {
            name: float(coefficients[index])
            for index, name in enumerate(FEATURE_NAMES)
        },
        "intercept_percentage_points": 0.0,
        "training_feature_ranges": train_ranges,
        "protocol_id": next(iter(protocol_ids)),
        "instrument_calibration_id": next(iter(instrument_ids)),
        "condition_id": next(iter(condition_ids)),
        "training_specimen_ids": train_specimens,
        "specimen_balanced_uncertainty_weighting": True,
        "weighting_semantics": (
            "within-specimen inverse-variance weights are normalized so each physical "
            "specimen contributes equal total training weight"
        ),
        "calibration_input_sha256": hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    return {
        "schema_version": "wameed.power-loss-calibration-report.v1",
        "status": "CALIBRATED_WITH_SPECIMEN_DISJOINT_HOLDOUT",
        "model": model,
        "split": {
            **split_record,
            "split_sha256": hashlib.sha256(split_bytes).hexdigest(),
        },
        "metrics": {
            "calibration_measurement_rows": train_metrics,
            "calibration_specimen_balanced": balanced_train_metrics,
            "independent_specimen_test": balanced_test_metrics,
            "independent_measurement_rows_test": test_metrics,
            "weighted_training_residual_norm": float(weighted_residual_norm),
            "test_measurements_outside_training_feature_range": int(np.count_nonzero(out_of_domain)),
            "test_measurement_count": int(len(y_test)),
        },
        "scientific_scope": {
            "held_out_specimens_used_for_model_fit": False,
            "test_used_for_model_selection": False,
            "external_site_validation": False,
            "field_generalization_claim_allowed": False,
            "protocol_specific": True,
            "limitations": (
                "Valid only for the declared measurement protocol, calibration IDs, "
                "feature extraction definitions and training feature domain. It is "
                "not a universal PV efficiency or Pmax predictor."
            ),
        },
        "input_manifest_sha256": model["calibration_input_sha256"],
    }


def predict_power_loss(
    model: dict,
    features: dict,
    *,
    protocol_id: str,
    instrument_calibration_id: str,
    condition_id: str,
) -> dict:
    """Predict only inside the fitted protocol, instrument and observed conditions."""
    if model.get("schema_version") != "wameed.power-loss-calibration-model.v1":
        raise PowerCalibrationError("unsupported power-loss model artifact")
    if protocol_id != model.get("protocol_id"):
        raise PowerCalibrationError("prediction protocol_id does not match calibration")
    if instrument_calibration_id != model.get("instrument_calibration_id"):
        raise PowerCalibrationError(
            "prediction instrument_calibration_id does not match calibration"
        )
    if condition_id != model.get("condition_id"):
        raise PowerCalibrationError(
            "prediction condition_id does not match the calibrated measurement condition"
        )
    coefficients = model.get("coefficients", {})
    ranges = model.get("training_feature_ranges", {})
    score = 0.0
    out_of_domain = []
    for name in FEATURE_NAMES:
        value = features.get(name)
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value < 0:
            raise PowerCalibrationError(f"prediction feature {name} must be finite and non-negative")
        if name in {"defect_area_fraction", "interrupted_finger_fraction", "disconnected_finger_fraction"} and value > 1:
            raise PowerCalibrationError(f"prediction feature {name} must be within [0, 1]")
        score += float(coefficients[name]) * float(value) / FEATURE_SCALES[name]
        limits = ranges[name]
        if value < limits["minimum"] or value > limits["maximum"]:
            out_of_domain.append(name)
    return {
        "predicted_relative_power_loss_pct": float(score),
        "out_of_calibration_domain": bool(out_of_domain),
        "out_of_domain_features": out_of_domain,
        "claim_limit": "protocol-specific calibrated estimate; not measured power or universal Pmax",
    }


def validate_power_loss_calibration_input(
    source: str | Path | dict,
    *,
    minimum_specimens: int = 8,
) -> dict:
    """Validate a proposed calibration manifest without fitting or evaluating a model."""
    if minimum_specimens < 7:
        raise PowerCalibrationError("minimum_specimens must be at least seven")
    rows, payload = _load_rows(source)
    features, _, _, specimen_ids, measurement_ids = _validate_records(rows)
    scaled_features = features / np.asarray(
        [FEATURE_SCALES[name] for name in FEATURE_NAMES], dtype=np.float64
    )
    if np.linalg.matrix_rank(scaled_features) < len(FEATURE_NAMES):
        raise PowerCalibrationError(
            "calibration feature matrix is rank-deficient; collect independent variation "
            "for all declared features"
        )
    protocols = {str(row["reference_protocol_id"]).strip() for row in rows}
    calibrations = {
        str(row["reference_instrument_calibration_id"]).strip() for row in rows
    }
    conditions = {str(row["reference_condition_id"]).strip() for row in rows}
    if len(protocols) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical measurement protocol"
        )
    if len(calibrations) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical instrument calibration"
        )
    if len(conditions) != 1:
        raise PowerCalibrationError(
            "all calibration pairs must use one identical measurement condition"
        )
    specimens = sorted(set(specimen_ids))
    if len(specimens) < minimum_specimens:
        raise PowerCalibrationError(
            f"at least {minimum_specimens} independent physical specimens are required; "
            f"found {len(specimens)}"
        )
    return {
        "schema_version": "wameed.power-loss-calibration-input-readiness.v1",
        "status": "READY_FOR_CALIBRATION",
        "sample_count": len(rows),
        "independent_specimen_count": len(specimens),
        "specimen_ids": specimens,
        "measurement_ids": measurement_ids,
        "protocol_id": next(iter(protocols)),
        "instrument_calibration_id": next(iter(calibrations)),
        "condition_id": next(iter(conditions)),
        "input_manifest_sha256": hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "model_fit_performed": False,
        "held_out_validation_performed": False,
    }
