"""Check all selected local dataset layouts without downloading data."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wameed.common import write_json
from wameed.data.readiness import check_dataset_readiness


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--require-camera-reference", action="store_true")
    parser.add_argument("--require-topology-annotations", action="store_true")
    parser.add_argument("--require-electrical-pairs", action="store_true")
    parser.add_argument("--require-detection-annotations", action="store_true")
    parser.add_argument("--require-power-loss-calibration", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("model_artifacts/preflight/latest.json"),
    )
    args = parser.parse_args()
    report = check_dataset_readiness(
        args.data_root,
        require_camera_reference=args.require_camera_reference,
        require_topology_annotations=args.require_topology_annotations,
        require_electrical_pairs=args.require_electrical_pairs,
        require_detection_annotations=args.require_detection_annotations,
        require_power_loss_calibration=args.require_power_loss_calibration,
    )
    write_json(args.output, report, allow_nan=False)
    print(json.dumps({
        "status": report["status"],
        "ready_for_training": report["ready_for_training"],
        "datasets": [
            {
                "dataset_id": item["dataset_id"],
                "status": item["status"],
                "detail": item["detail"],
            }
            for item in report["datasets"]
        ],
        "blockers": report["blockers"],
        "report": str(args.output),
    }, indent=2))
    return 0 if report["ready_for_training"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
