#!/usr/bin/env python3
"""Run U-Net and SegFormerTiny on identical MSPS train/validation/test partitions."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.segmentation.training import run_phase7_model_comparison  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-images", type=Path, default=REPO / "data/raw/msps/train/images")
    parser.add_argument("--train-masks", type=Path, default=REPO / "data/raw/msps/train/masks")
    parser.add_argument("--test-images", type=Path, default=REPO / "data/raw/msps/test/images")
    parser.add_argument("--test-masks", type=Path, default=REPO / "data/raw/msps/test/masks")
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase7/comparison")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--image-size", type=int, default=320)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    try:
        result = run_phase7_model_comparison(
            train_images=args.train_images,
            train_masks=args.train_masks,
            test_images=args.test_images,
            test_masks=args.test_masks,
            output_dir=args.output_dir,
            seed=args.seed,
            image_size=args.image_size,
            batch_size=args.batch_size,
            epochs=args.epochs,
            learning_rate=args.learning_rate,
            device=args.device,
        )
    except Exception as exc:
        print(f"Phase 7 comparison stopped: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result["comparison"], indent=2))
    print(f"Full comparison record: {result['comparison_file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
