#!/usr/bin/env python3
"""Assemble traceable Phase 8/9 evidence and Phase 10 paired power inputs."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.common import write_json  # noqa: E402
from wameed.electrical.features import assemble_phase10_power_loss_input  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry-report", type=Path, required=True)
    parser.add_argument("--topology-report", type=Path, required=True)
    parser.add_argument("--feature-review", type=Path, required=True)
    parser.add_argument("--measurement-pairs", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--minimum-specimens", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        payload = assemble_phase10_power_loss_input(
            geometry_report_path=args.geometry_report,
            topology_report_path=args.topology_report,
            feature_review_manifest_path=args.feature_review,
            measurement_pairs_manifest_path=args.measurement_pairs,
            calibration_path=args.calibration,
            minimum_specimens=args.minimum_specimens,
        )
        write_json(args.output, payload, allow_nan=False)
    except Exception as exc:
        print(f"Phase 10 feature assembly stopped: {exc}", file=sys.stderr)
        return 2
    print(f"Phase 10 feature input written: {args.output.resolve()}")
    print(f"Paired measurements: {payload['assembly']['paired_measurement_count']}")
    print(f"Independent specimens: {payload['assembly']['independent_specimen_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
