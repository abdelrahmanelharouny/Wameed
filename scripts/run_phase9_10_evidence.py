"""Run evidence-backed Phase 9 topology and Phase 10 measured-power manifests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wameed.electrical.evidence import (
    compare_electrical_manifest,
    evaluate_topology_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topology-manifest", type=Path)
    parser.add_argument("--electrical-manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("model_artifacts/electrical"))
    args = parser.parse_args()
    if args.topology_manifest is None and args.electrical_manifest is None:
        parser.error("provide at least one evidence manifest")
    summary = {"topology_samples": 0, "electrical_pairs": 0}
    if args.topology_manifest is not None:
        report = evaluate_topology_manifest(
            args.topology_manifest, args.output_dir / "phase9_topology_report.json"
        )
        summary["topology_samples"] = report["sample_count"]
    if args.electrical_manifest is not None:
        report = compare_electrical_manifest(
            args.electrical_manifest, args.output_dir / "phase10_power_report.json"
        )
        summary["electrical_pairs"] = report["pair_count"]
    summary["output_dir"] = str(args.output_dir)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
