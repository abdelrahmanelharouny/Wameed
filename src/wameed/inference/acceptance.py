"""Numerical-parity and device-budget acceptance for optimized inference candidates."""
from __future__ import annotations

import math


def compare_outputs(reference, candidate) -> dict:
    """Return numeric parity statistics for equally-shaped NumPy-compatible outputs."""
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover
        raise ImportError("output comparison requires NumPy") from exc
    expected = np.asarray(reference, dtype=np.float64)
    actual = np.asarray(candidate, dtype=np.float64)
    if expected.shape != actual.shape:
        return {
            "shape_match": False,
            "reference_shape": list(expected.shape),
            "candidate_shape": list(actual.shape),
            "max_absolute_error": None,
            "mean_absolute_error": None,
            "max_relative_error": None,
            "argmax_agreement": False,
        }
    if not np.isfinite(expected).all() or not np.isfinite(actual).all():
        raise ValueError("reference and candidate outputs must contain only finite values")
    absolute = np.abs(expected - actual)
    relative = absolute / np.maximum(np.abs(expected), 1e-8)
    left = expected.reshape(-1)
    right = actual.reshape(-1)
    return {
        "shape_match": True,
        "reference_shape": list(expected.shape),
        "candidate_shape": list(actual.shape),
        "max_absolute_error": float(absolute.max()) if absolute.size else 0.0,
        "mean_absolute_error": float(absolute.mean()) if absolute.size else 0.0,
        "max_relative_error": float(relative.max()) if relative.size else 0.0,
        "argmax_agreement": bool(np.array_equal(np.argmax(left), np.argmax(right)))
        if left.size else True,
    }


def evaluate_edge_acceptance(
    parity: dict,
    benchmark: dict,
    *,
    max_p95_latency_ms: float,
    max_peak_memory_bytes: int | None = None,
    max_mean_absolute_error: float = 1e-3,
    require_argmax_agreement: bool = True,
) -> dict:
    """Evaluate declared device budgets without inventing a target-device result."""
    for name, value in (
        ("max_p95_latency_ms", max_p95_latency_ms),
        ("max_mean_absolute_error", max_mean_absolute_error),
    ):
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value <= 0:
            raise ValueError(f"{name} must be a finite positive number")
    latency = benchmark.get("latency", {}).get("p95_ms")
    memory = benchmark.get("peak_memory_bytes")
    checks = {
        "output_shape_match": bool(parity.get("shape_match")),
        "mean_absolute_error": (
            parity.get("mean_absolute_error") is not None
            and parity["mean_absolute_error"] <= max_mean_absolute_error
        ),
        "argmax_agreement": (
            bool(parity.get("argmax_agreement")) if require_argmax_agreement else True
        ),
        "p95_latency_budget": (
            isinstance(latency, (int, float)) and math.isfinite(float(latency))
            and latency >= 0 and latency <= max_p95_latency_ms
        ),
        "memory_budget": (
            True if max_peak_memory_bytes is None else (
                isinstance(memory, (int, float)) and memory >= 0
                and memory <= max_peak_memory_bytes
            )
        ),
    }
    missing = []
    if latency is None:
        missing.append("p95_latency_ms")
    if max_peak_memory_bytes is not None and memory is None:
        missing.append("peak_memory_bytes")
    passed = all(checks.values())
    status = "PASS" if passed else ("BLOCKED" if missing else "FAIL")
    return {
        "schema_version": "wameed.edge-acceptance.v1",
        "status": status,
        "checks": checks,
        "missing_measurements": missing,
        "budgets": {
            "max_p95_latency_ms": float(max_p95_latency_ms),
            "max_peak_memory_bytes": max_peak_memory_bytes,
            "max_mean_absolute_error": float(max_mean_absolute_error),
            "require_argmax_agreement": bool(require_argmax_agreement),
        },
        "interpretation": (
            "PASS applies only to the exact recorded hardware/runtime/input profile."
            if passed else "Candidate is not accepted; resolve failed checks or collect missing measurements."
        ),
    }
