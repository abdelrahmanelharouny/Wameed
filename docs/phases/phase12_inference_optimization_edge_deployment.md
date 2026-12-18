# Phase 12 — Inference Optimization & Edge Deployment

**Status:** software tooling foundation implemented; target-device acceptance pending.

## Scope

Phase 12 is responsible for repeatable profiling, model export, precision optimization,
runtime selection and measured edge acceptance. It does not change model weights or
decision thresholds without a versioned experiment and validation-only evidence.

## Delivered software

- Inference artifact manifests bind a model file to SHA-256, task, architecture, input
  shape/dtype, preprocessing/postprocessing, labels, training provenance and runtime.
- PyTorch-to-ONNX export checks the exported graph and writes a checksummed manifest.
- ONNX Runtime adapter supports explicitly selected execution providers.
- ONNX static QDQ INT8 quantization requires caller-supplied calibration batches.
- TensorRT engine build uses the NVIDIA trtexec utility; INT8 requires an explicit
  calibration cache.
- Benchmark helper reports raw-sample P50/P95/P99, mean, min/max, throughput and optional
  backend-specific peak-memory measurements. Warm-up is excluded.
- Edge acceptance checks numerical parity, class-decision agreement, P95 latency and
  optional device-memory budget.
- The edge profile keeps unknown hardware budgets unset rather than inventing target
  specifications.

## Required execution order

1. Train and accept a baseline on the approved dataset split.
2. Export ONNX and verify the source checkpoint hash and input contract.
3. Compare baseline and exported outputs on a fixed validation corpus.
4. Benchmark CPU and every available target execution provider after warm-up.
5. Calibrate INT8 only on an approved representative calibration partition.
6. Re-run parity, task metrics and P50/P95/P99 on the actual target hardware.
7. Record temperature/clock/power state, memory, software versions and camera ingest
   separately. Repeat under a documented thermal soak.
8. Promote only the artifact whose exact device/profile satisfies all budgets.

## Acceptance gates

- No target hardware identity or throughput/latency budget is currently supplied;
  performance acceptance is therefore **BLOCKED**.
- ONNX export, TensorRT installation and CUDA execution are optional platform operations,
  not assumed to exist in CI.
- Quantized models are not accepted on file size or CPU timing alone. Classification
  macro-F1/calibration, detection AP/recall and segmentation Dice/IoU/thin-structure
  metrics must remain within pre-registered task-specific tolerances.
- P50/P95/P99 must be measured on the target device with target input resolution,
  batch size, thermal envelope and production pre/post-processing.
- Preview FPS, capture latency, model latency and end-to-end inspection latency are
  separate measurements.

## API and installation

The Python API is available in the inference package. ONNX export requires the
onnx-export extra; ONNX Runtime and static quantization require the inference extra.
TensorRT requires NVIDIA's separately installed SDK and trtexec. No licensed dataset or
model weights are included in this repository.
