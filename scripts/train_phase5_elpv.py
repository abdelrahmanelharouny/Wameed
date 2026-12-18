#!/usr/bin/env python3
"""Train the Phase 5 ELPV severity baselines (research/non-commercial only)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

try:
    from wameed.classification.training import run_phase5_experiment  # noqa: E402
except ImportError as exc:  # pragma: no cover - exercised on minimal installations
    print(f"Phase 5 training dependencies are missing: {exc}. Install with pip install -e '.[ml]'.", file=sys.stderr)
    raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=REPO / "configs/models/elpv_classification.yaml")
    parser.add_argument("--elpv-root", type=Path, default=REPO / "data/raw/elpv")
    parser.add_argument("--split-manifest", type=Path, default=REPO / "data/manifests/elpv/split_manifest.json")
    parser.add_argument("--split-summary", type=Path, default=REPO / "data/manifests/elpv/split_summary.json")
    parser.add_argument("--class-distribution", type=Path, default=REPO / "data/manifests/elpv/class_distribution.json")
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase5/elpv")
    parser.add_argument("--models", choices=("both", "hog_svm", "resnet18"), default="both")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--image-size", type=int, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--patience", type=int, default=None)
    parser.add_argument("--min-coverage", type=float, default=None)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    try:
        import yaml
        config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
        seed = args.seed if args.seed is not None else config.get("seed", 42)
        image_size = args.image_size if args.image_size is not None else config["input"]["image_size"]
        model_cfg = config["models"]["resnet18"]
        epochs = args.epochs if args.epochs is not None else model_cfg["epochs"]
        batch_size = args.batch_size if args.batch_size is not None else model_cfg["batch_size"]
        patience = args.patience if args.patience is not None else model_cfg["early_stopping"]["patience"]
        min_coverage = args.min_coverage if args.min_coverage is not None else config["calibration"]["min_coverage_target"]
        if args.config.resolve() != (REPO / "configs/models/elpv_classification.yaml").resolve():
            print(f"Using custom Phase 5 config: {args.config}")
        record = run_phase5_experiment(
            elpv_root=args.elpv_root, split_manifest=args.split_manifest,
            split_summary=args.split_summary, class_distribution=args.class_distribution,
            output_dir=args.output_dir, models=args.models, seed=seed, image_size=image_size,
            epochs=epochs, batch_size=batch_size, patience=patience,
            min_coverage=min_coverage, device=args.device, config_path=args.config,
        )
    except Exception as exc:
        print(f"Phase 5 training stopped: {exc}", file=sys.stderr)
        return 2
    print(f"Phase 5 experiment complete: {args.output_dir.resolve()}")
    for item in record["models"]:
        print(
            f"{item['model']}: validation macro-F1={item['validation_macro_f1']:.4f}; "
            f"test macro-F1={item['test']['macro_f1']:.4f}; "
            f"test ordinal MAE={item['test']['ordinal_severity_mae']:.4f}"
        )
    print("Model ranking uses validation only; the test split was not used for selection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
