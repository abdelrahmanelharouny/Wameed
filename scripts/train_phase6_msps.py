#!/usr/bin/env python3
"""Train the Phase 6 one-class MSPS Faster R-CNN baseline."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.detection.training import run_phase6_msps_experiment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-images", type=Path, default=REPO / "data/raw/msps/train/images")
    parser.add_argument("--train-masks", type=Path, default=REPO / "data/raw/msps/train/masks")
    parser.add_argument("--test-images", type=Path, default=REPO / "data/raw/msps/test/images")
    parser.add_argument("--test-masks", type=Path, default=REPO / "data/raw/msps/test/masks")
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase6/msps")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--learning-rate", type=float, default=0.005)
    parser.add_argument("--min-component-area", type=int, default=1)
    parser.add_argument("--min-size", type=int, default=640)
    parser.add_argument("--max-size", type=int, default=960)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()

    try:
        result = run_phase6_msps_experiment(
            train_images=args.train_images,
            train_masks=args.train_masks,
            test_images=args.test_images,
            test_masks=args.test_masks,
            output_dir=args.output_dir,
            seed=args.seed,
            validation_fraction=args.validation_fraction,
            batch_size=args.batch_size,
            epochs=args.epochs,
            learning_rate=args.learning_rate,
            min_component_area=args.min_component_area,
            min_size=args.min_size,
            max_size=args.max_size,
            device=args.device,
        )
    except Exception as exc:
        print(f"Phase 6 training stopped: {exc}", file=sys.stderr)
        return 2

    print(f"Phase 6 experiment complete: {args.output_dir.resolve()}")
    print(
        f"Validation AP50={result['validation']['AP50']:.4f}; "
        f"held-out test AP50={result['test']['AP50']:.4f}; "
        f"test AP50:95={result['test']['AP50_95']:.4f}"
    )
    print("Test metrics were computed once after validation checkpoint selection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
