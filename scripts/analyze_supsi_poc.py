"""Create the protocol-specific SUPSI electrical-data proof-of-concept report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wameed.common import write_json
from wameed.data.supsi_analysis import build_supsi_poc_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=Path("data/raw/supsi/PV_EL_HDR_BW_Test_DB"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("model_artifacts/phase10/supsi_poc_report.json"),
    )
    args = parser.parse_args()
    report = build_supsi_poc_report(args.dataset_root)
    write_json(args.output, report, allow_nan=False)
    print(json.dumps({
        "status": report["status"],
        "measurement_sets": report["measurement_sets"],
        "physical_specimens": report["physical_specimens"],
        "power_output_loss_pct_protocol_stats": report["power_output_loss_pct_protocol_stats"],
        "p_alo_light_mw_stats": report["p_alo_light_mw_stats"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
