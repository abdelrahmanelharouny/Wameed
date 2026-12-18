#!/usr/bin/env python3
"""Fit and independently test the Phase 10 protocol-specific power-loss model."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.electrical.power_model import fit_power_loss_calibration  # noqa: E402
from wameed.common import write_json  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_manifest", type=Path)
    parser.add_argument("--output", type=Path, default=REPO / "model_artifacts/phase10/power_loss_calibration.json")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--test-fraction", type=float, default=0.25)
    parser.add_argument("--minimum-specimens", type=int, default=8)
    args = parser.parse_args()
    try:
        report = fit_power_loss_calibration(
            args.input_manifest,
            seed=args.seed,
            test_fraction=args.test_fraction,
            minimum_specimens=args.minimum_specimens,
        )
        write_json(args.output, report, allow_nan=False)
    except Exception as exc:
        print(f"Phase 10 calibration stopped: {exc}", file=sys.stderr)
        return 2
    print(f"Calibration model saved: {args.output.resolve()}")
    print(
        "Independent specimen test MAE="
        f"{report['metrics']['independent_specimen_test']['mae_percentage_points']:.3f} "
        "percentage points"
    )
    print("External field generalization is not claimed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
