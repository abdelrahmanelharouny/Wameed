"""Process an image directory through the durable capture runtime."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wameed.hardware.camera import FileImageSource
from wameed.imaging.pipeline import run_file
from wameed.runtime import BackpressureError, CaptureRuntime

SUPPORTED = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/imaging/elpv.yaml"))
    parser.add_argument("--output-dir", type=Path, default=Path("capture_runs"))
    parser.add_argument("--queue-capacity", type=int, default=8)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--full-policy", choices=("block", "reject"), default="block")
    args = parser.parse_args()
    if not args.input_dir.is_dir():
        parser.error(f"input directory does not exist: {args.input_dir}")
    if not args.config.is_file():
        parser.error(f"pipeline config does not exist: {args.config}")
    paths = sorted(
        p for p in args.input_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED
    )
    if not paths:
        parser.error("no supported images were found")

    source = FileImageSource(paths, source_id="file_batch")

    def processor(frame, folder):
        return run_file(
            folder / "source.png", args.config, image_id=frame.metadata.capture_id
        ).to_dict()

    runtime = CaptureRuntime(
        source,
        processor,
        args.output_dir,
        queue_capacity=args.queue_capacity,
        worker_count=args.workers,
        full_policy=args.full_policy,
    )
    counts = {"submitted": 0, "backpressure_rejected": 0}
    runtime.start()
    try:
        for _ in paths:
            try:
                runtime.capture_once()
                counts["submitted"] += 1
            except BackpressureError as exc:
                counts["backpressure_rejected"] += 1
                print(f"Persisted but not queued: {exc.capture_id}")
    finally:
        runtime.stop(drain=True)
    counts["total_source_images"] = len(paths)
    counts["runtime"] = runtime.snapshot()
    print(json.dumps(counts, indent=2, sort_keys=True))
    return 0 if counts["backpressure_rejected"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
