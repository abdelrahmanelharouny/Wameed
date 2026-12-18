#!/usr/bin/env python3
"""Run a real GenICam camera through the durable Wameed imaging runtime."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.hardware import GenICamCameraAdapter  # noqa: E402
from wameed.imaging.pipeline import run_file  # noqa: E402
from wameed.runtime import BackpressureError, CaptureRuntime  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cti", type=Path, default=os.environ.get("WAMEED_GENICAM_CTI"))
    parser.add_argument("--serial", default=os.environ.get("WAMEED_GENICAM_SERIAL"))
    parser.add_argument("--config", type=Path, default=REPO / "configs/imaging/elpv.yaml")
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase11/genicam")
    parser.add_argument("--captures", type=int, default=10)
    parser.add_argument("--timeout-ms", type=int, default=5000)
    parser.add_argument("--queue-timeout", type=float, default=10.0)
    parser.add_argument("--queue-capacity", type=int, default=4)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--full-policy", choices=("block", "reject"), default="block")
    args = parser.parse_args()
    if args.cti is None or not args.serial:
        parser.error("provide --cti/--serial or set WAMEED_GENICAM_CTI/WAMEED_GENICAM_SERIAL")
    if not args.cti.is_file():
        parser.error(f"GenICam CTI producer does not exist: {args.cti}")
    if not args.config.is_file():
        parser.error(f"pipeline config does not exist: {args.config}")
    if args.captures < 1 or args.timeout_ms < 1 or args.queue_capacity < 1 or args.workers < 1:
        parser.error("captures, timeout-ms, queue-capacity and workers must be positive")
    if args.queue_timeout < 0:
        parser.error("queue-timeout cannot be negative")

    adapter = GenICamCameraAdapter(args.cti, args.serial, timeout_ms=args.timeout_ms)

    def processor(frame, capture_dir):
        return run_file(
            capture_dir / "source.png",
            args.config,
            image_id=frame.metadata.capture_id,
        ).to_dict()

    runtime = CaptureRuntime(
        adapter,
        processor,
        args.output_dir,
        queue_capacity=args.queue_capacity,
        worker_count=args.workers,
        full_policy=args.full_policy,
    )
    capture_ids = []
    rejected = []
    error = None
    runtime.start()
    try:
        for _ in range(args.captures):
            try:
                capture_ids.append(runtime.capture_once(timeout=args.queue_timeout))
            except BackpressureError as exc:
                rejected.append({
                    "capture_id": exc.capture_id,
                    "status": exc.status,
                    "source_path": str(exc.source_path),
                })
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        runtime.stop(drain=True)

    statuses = {}
    for capture_id in capture_ids:
        status_path = Path(args.output_dir).expanduser().resolve() / capture_id / "status.json"
        try:
            statuses[capture_id] = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception as exc:
            statuses[capture_id] = {
                "status": "STATUS_UNAVAILABLE",
                "error": f"{type(exc).__name__}: {exc}",
            }

    summary = {
        "schema_version": "wameed.genicam-capture-run.v1",
        "requested_captures": args.captures,
        "queued_capture_count": len(capture_ids),
        "backpressure_rejections": rejected,
        "capture_statuses": statuses,
        "runtime": runtime.snapshot(),
        "error": error,
        "hardware_validated": (
            error is None
            and bool(capture_ids)
            and not rejected
            and all(item.get("status") == "COMPLETE" for item in statuses.values())
            and runtime.snapshot()["worker_error_count"] == 0
        ),
        "interpretation_limit": (
            "A successful acquisition run validates this camera/CTI/configuration path only. "
            "It is not a validated production throughput or electrical diagnostic claim."
        ),
    }
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "genicam_run_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    failed = (
        error is not None
        or bool(rejected)
        or runtime.snapshot()["worker_error_count"] > 0
        or any(item.get("status") != "COMPLETE" for item in statuses.values())
    )
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
