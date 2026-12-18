"""Repeatable model inference profiling with percentile-based latency reports."""
from __future__ import annotations

import math
import os
import platform
import statistics
import time
from datetime import datetime, timezone
from importlib import metadata


def summarize_latency(samples_ms: list[float]) -> dict:
    """Summarize raw per-inference latencies; percentiles require at least one sample."""
    if not samples_ms:
        raise ValueError("latency samples cannot be empty")
    values = sorted(float(value) for value in samples_ms)
    if any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError("latency values must be finite and non-negative")

    def percentile(percent: float) -> float:
        position = (len(values) - 1) * percent / 100.0
        lower = int(position)
        upper = min(lower + 1, len(values) - 1)
        weight = position - lower
        return values[lower] * (1.0 - weight) + values[upper] * weight

    return {
        "sample_count": len(values),
        "mean_ms": statistics.fmean(values),
        "p50_ms": percentile(50),
        "p95_ms": percentile(95),
        "p99_ms": percentile(99),
        "min_ms": values[0],
        "max_ms": values[-1],
    }


def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def benchmark_callable(
    infer,
    inputs,
    *,
    warmup_runs: int = 10,
    measured_runs: int = 100,
    synchronize=None,
    memory_probe=None,
    device: str = "unspecified",
    backend: str = "custom",
) -> dict:
    """Benchmark inference after warm-up; asynchronous device work may be synchronized.

    memory_probe may return backend-specific peak memory in bytes. It is not inferred
    from Python allocations and must return a finite non-negative number.
    """
    if warmup_runs < 0 or measured_runs < 2:
        raise ValueError("warmup_runs must be >= 0 and measured_runs must be >= 2")
    for _ in range(warmup_runs):
        infer(inputs)
    if synchronize is not None:
        synchronize()

    samples = []
    t0 = time.perf_counter()
    for _ in range(measured_runs):
        start = time.perf_counter()
        infer(inputs)
        if synchronize is not None:
            synchronize()
        samples.append((time.perf_counter() - start) * 1000.0)
    elapsed = time.perf_counter() - t0

    memory_peak = memory_probe() if memory_probe is not None else None
    if memory_peak is not None and (
        not isinstance(memory_peak, (int, float))
        or not math.isfinite(float(memory_peak))
        or memory_peak < 0
    ):
        raise ValueError("memory_probe must return finite non-negative bytes")
    latency = summarize_latency(samples)
    return {
        "schema_version": "wameed.inference-benchmark.v1",
        "backend": backend,
        "device": device,
        "warmup_runs": warmup_runs,
        "measured_runs": measured_runs,
        "latency": latency,
        "throughput_inferences_per_second": measured_runs / elapsed if elapsed > 0 else None,
        "peak_memory_bytes": int(memory_peak) if memory_peak is not None else None,
        "memory_measurement_note": (
            "backend-specific probe; null means no device-memory probe was supplied"
        ),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or None,
            "cpu_count": os.cpu_count(),
            "torch": _package_version("torch"),
            "onnxruntime": _package_version("onnxruntime"),
            "tensorrt": _package_version("tensorrt"),
        },
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
