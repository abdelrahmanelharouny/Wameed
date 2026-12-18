from __future__ import annotations

import json

import pytest

from wameed.inference.acceptance import compare_outputs, evaluate_edge_acceptance
from wameed.inference.artifacts import (
    InferenceArtifactError,
    load_artifact_manifest,
    write_artifact_manifest,
)
from wameed.inference.benchmark import benchmark_callable, summarize_latency


def test_artifact_manifest_hashes_model_and_verifies_it(tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"onnx-placeholder")
    manifest_path = write_artifact_manifest(
        tmp_path,
        model_id="demo",
        task="classification",
        architecture="test-model",
        model_format="onnx",
        model_file="model.onnx",
        input_spec={"shape": [1, 1, 32, 32], "dtype": "float32"},
    )
    payload = load_artifact_manifest(manifest_path)
    assert payload["model"]["sha256"]
    assert payload["input_spec"]["shape"] == [1, 1, 32, 32]


def test_artifact_manifest_rejects_path_traversal_and_checksum_drift(tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"model")
    with pytest.raises(InferenceArtifactError, match="stay inside"):
        write_artifact_manifest(
            tmp_path,
            model_id="bad",
            task="classification",
            architecture="test",
            model_format="onnx",
            model_file="../outside.onnx",
            input_spec={"shape": [1, 1, 8, 8], "dtype": "float32"},
        )
    manifest = write_artifact_manifest(
        tmp_path,
        model_id="good",
        task="classification",
        architecture="test",
        model_format="onnx",
        model_file="model.onnx",
        input_spec={"shape": [1, 1, 8, 8], "dtype": "float32"},
    )
    (tmp_path / "model.onnx").write_bytes(b"changed")
    with pytest.raises(InferenceArtifactError, match="SHA-256 mismatch"):
        load_artifact_manifest(manifest)


def test_artifact_manifest_rejects_invalid_input_shape(tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"model")
    with pytest.raises(InferenceArtifactError, match="positive integer"):
        write_artifact_manifest(
            tmp_path,
            model_id="bad",
            task="classification",
            architecture="test",
            model_format="onnx",
            model_file="model.onnx",
            input_spec={"shape": [1, 0, 8, 8], "dtype": "float32"},
        )


def test_artifact_manifest_rejects_symlinked_model_file(tmp_path):
    target = tmp_path / "target.onnx"
    target.write_bytes(b"model")
    (tmp_path / "link.onnx").symlink_to(target)
    with pytest.raises(InferenceArtifactError, match="symbolic links"):
        write_artifact_manifest(
            tmp_path,
            model_id="bad-link",
            task="classification",
            architecture="test",
            model_format="onnx",
            model_file="link.onnx",
            input_spec={"shape": [1, 1, 8, 8], "dtype": "float32"},
        )


def test_benchmark_excludes_warmup_and_reports_percentiles():
    calls = []
    result = benchmark_callable(
        lambda value: calls.append(value),
        "input",
        warmup_runs=3,
        measured_runs=8,
        device="cpu",
        backend="fake",
    )
    assert len(calls) == 11
    assert result["warmup_runs"] == 3
    assert result["latency"]["sample_count"] == 8
    assert result["latency"]["p95_ms"] >= result["latency"]["p50_ms"]


def test_benchmark_rejects_invalid_memory_probe():
    with pytest.raises(ValueError, match="memory_probe"):
        benchmark_callable(
            lambda value: value,
            1,
            warmup_runs=0,
            measured_runs=2,
            memory_probe=lambda: float("inf"),
        )


def test_latency_percentiles_and_empty_input():
    summary = summarize_latency([1, 2, 3, 4, 5])
    assert summary["p50_ms"] == pytest.approx(3)
    assert summary["p95_ms"] == pytest.approx(4.8)
    with pytest.raises(ValueError, match="cannot be empty"):
        summarize_latency([])


def test_edge_acceptance_requires_latency_and_parity():
    parity = compare_outputs([0.1, 0.9], [0.1001, 0.8999])
    benchmark = {"latency": {"p95_ms": 8.0}, "peak_memory_bytes": 1024}
    result = evaluate_edge_acceptance(
        parity,
        benchmark,
        max_p95_latency_ms=10,
        max_peak_memory_bytes=2048,
        max_mean_absolute_error=0.001,
    )
    assert result["status"] == "PASS"
    assert result["checks"]["argmax_agreement"] is True


def test_edge_acceptance_blocks_when_device_memory_not_measured():
    parity = compare_outputs([0.1, 0.9], [0.1, 0.9])
    result = evaluate_edge_acceptance(
        parity,
        {"latency": {"p95_ms": 5}, "peak_memory_bytes": None},
        max_p95_latency_ms=10,
        max_peak_memory_bytes=1024,
    )
    assert result["status"] == "BLOCKED"
    assert "peak_memory_bytes" in result["missing_measurements"]
    assert json.loads(json.dumps(result))["status"] == "BLOCKED"


def test_edge_acceptance_rejects_wrong_shapes_and_low_budget():
    parity = compare_outputs([0.1, 0.9], [0.1])
    result = evaluate_edge_acceptance(
        parity,
        {"latency": {"p95_ms": 25}, "peak_memory_bytes": 100},
        max_p95_latency_ms=10,
        max_peak_memory_bytes=1000,
    )
    assert result["status"] == "FAIL"
    assert result["checks"]["output_shape_match"] is False
    assert result["checks"]["p95_latency_budget"] is False
