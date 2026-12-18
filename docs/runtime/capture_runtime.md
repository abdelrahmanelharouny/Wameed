# Phase 11 — Durable Capture Runtime

**Software baseline:** implemented on main. Real camera hardware integration and throughput acceptance remain separate gates.

## Runtime contract

1. Capture metadata and the original frame are persisted before queue admission.
2. A bounded worker queue prevents unbounded memory growth.
3. Default full-queue policy is block: the producer waits for capacity.
4. Optional reject policy preserves the image and records BACKPRESSURE_REJECTED before returning an explicit error.
5. Each capture has capture.json, source.png, status.json, and either result.json or error.json.
6. An append-only events.jsonl records acquisition, queue admission, processing, completion, failure and backpressure.
7. Shutdown drains queued diagnostic captures; non-draining shutdown is intentionally disabled.

A real camera adapter must document whether it can pause acquisition, use trigger gating, or buffer upstream when the host blocks. This queue alone does not prove zero sensor-side loss or meet a real-time throughput target.

## File-batch demonstration

    python scripts/run_capture_runtime.py path/to/input-images --config configs/imaging/elpv.yaml --output-dir capture_runs

The script uses FileImageSource through the CameraAdapter contract. The stored source image is passed through the existing imaging pipeline and its processing report is persisted.

## Acceptance boundary

Synthetic tests verify source persistence, normal processing, processor-failure recording, reject-mode retention and lifecycle guards. Real-camera hardware-in-the-loop, trigger/backpressure behavior and P50/P95 timing still require the selected camera and approved lab setup.
