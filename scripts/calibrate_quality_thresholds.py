#!/usr/bin/env python3
"""Calibrate camera-specific FR-004 quality thresholds from adjudicated captures."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.imaging.calibration import (  # noqa: E402
    CalibrationError,
    calibrate_quality_thresholds,
    write_calibration_profile,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="adjudicated reference-capture JSON manifest")
    parser.add_argument("--output", type=Path, required=True, help="output calibration profile JSON")
    parser.add_argument("--target-sensitivity", type=float, default=0.90)
    parser.add_argument("--min-class-samples", type=int, default=5)
    parser.add_argument("--min-validation-class-samples", type=int, default=3)
    parser.add_argument("--min-verdict-accuracy", type=float, default=0.80)
    args = parser.parse_args()
    try:
        profile = calibrate_quality_thresholds(
            args.manifest,
            target_sensitivity=args.target_sensitivity,
            min_class_samples=args.min_class_samples,
            min_validation_class_samples=args.min_validation_class_samples,
            min_verdict_accuracy=args.min_verdict_accuracy,
        )
        output = write_calibration_profile(profile, args.output)
    except CalibrationError as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status": profile["status"],
        "accepted": profile["accepted"],
        "camera_profile_id": profile["camera_profile_id"],
        "reference_set_id": profile["reference_set_id"],
        "threshold_source": profile["threshold_source"],
        "validation_verdict_accuracy": profile["validation"]["verdict_accuracy"],
        "acceptance_reasons": profile["acceptance_reasons"],
        "output": str(output),
    }, indent=2))
    return 0 if profile["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
