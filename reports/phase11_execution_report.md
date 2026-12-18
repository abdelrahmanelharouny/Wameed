# Phase 11 — Durable Capture Runtime Execution Report

**Code location:** main · **Software implementation:** delivered · **Hardware acceptance:** pending real camera HIL.

## Delivered

- CaptureRuntime wraps the existing CameraAdapter interface.
- Source frame + metadata persist before queue admission.
- Bounded multi-worker queue with block/reject policy.
- Reject policy retains source and records BACKPRESSURE_REJECTED.
- Per-capture status/result/error artifacts and append-only fsynced event log.
- Graceful drain on shutdown; no silent pending-job cancellation.
- File-batch CLI runs the existing imaging pipeline through the runtime.
- Synthetic tests cover successful jobs, queue-full retention, worker errors and lifecycle.

## Limits

Mock/file mode does not establish camera SDK compatibility, hardware trigger behavior, sensor-side buffer guarantees or real-time throughput. Those require the selected camera and an approved HIL protocol.
