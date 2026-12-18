#!/usr/bin/env python3
"""Train the reviewed multi-class Phase 6 Faster R-CNN model from COCO labels."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.detection.training import run_phase6_multiclass_coco_experiment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-images", type=Path, required=True)
    parser.add_argument("--train-annotations", type=Path, required=True)
    parser.add_argument("--test-images", type=Path, required=True)
    parser.add_argument("--test-annotations", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase6/multiclass")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--validation-fraction", type=float, default=0.20)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--learning-rate", type=float, default=0.002)
    parser.add_argument("--min-size", type=int, default=640)
    parser.add_argument("--max-size", type=int, default=960)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    try:
        record = run_phase6_multiclass_coco_experiment(
            train_images=args.train_images,
            train_annotations=args.train_annotations,
            test_images=args.test_images,
            test_annotations=args.test_annotations,
            output_dir=args.output_dir,
            seed=args.seed,
            validation_fraction=args.validation_fraction,
            batch_size=args.batch_size,
            epochs=args.epochs,
            learning_rate=args.learning_rate,
            min_size=args.min_size,
            max_size=args.max_size,
            device=args.device,
        )
    except Exception as exc:
        print(f"Phase 6 multi-class training stopped: {exc}", file=sys.stderr)
        return 2
    print(f"Phase 6 multi-class run complete: {record['artifact_directory']}")
    print(f"Validation macro AP50={record['validation']['macro_AP50']:.4f}")
    print(f"Held-out test macro AP50={record['test']['macro_AP50']:.4f}")
    print("Held-out specimen groups were evaluated once after model selection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
