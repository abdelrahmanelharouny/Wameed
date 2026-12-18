"""Train the Phase 7 MSPS binary semantic-segmentation baseline."""
from __future__ import annotations

import argparse
import json

from wameed.segmentation.training import run_phase7_msps_experiment


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Train Wameed's U-Net segmentation baseline on the official MSPS split."
    )
    parser.add_argument("--train-images", default="data/raw/msps/train/images")
    parser.add_argument("--train-masks", default="data/raw/msps/train/masks")
    parser.add_argument("--test-images", default="data/raw/msps/test/images")
    parser.add_argument("--test-masks", default="data/raw/msps/test/masks")
    parser.add_argument("--output-dir", default="model_artifacts/phase7/msps")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--image-size", type=int, default=320)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    record = run_phase7_msps_experiment(
        train_images=args.train_images,
        train_masks=args.train_masks,
        test_images=args.test_images,
        test_masks=args.test_masks,
        output_dir=args.output_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        image_size=args.image_size,
        learning_rate=args.learning_rate,
        validation_fraction=args.validation_fraction,
        seed=args.seed,
        device=args.device,
    )
    print(json.dumps(record, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
