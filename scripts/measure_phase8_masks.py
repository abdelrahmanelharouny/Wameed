#!/usr/bin/env python3
"""Apply a validated planar calibration to Phase 7 predicted test masks."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.geometry.calibration import (  # noqa: E402
    CellGrid, calibrated_geometry_metrics, load_calibration,
)
from wameed.common import write_json  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--cell-grid", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        experiment = args.experiment_dir.expanduser().resolve()
        prediction_path = experiment / "test_predictions.json"
        predictions = json.loads(prediction_path.read_text(encoding="utf-8"))
        calibration = load_calibration(args.calibration)
        grid = None
        if args.cell_grid is not None:
            grid_payload = json.loads(args.cell_grid.read_text(encoding="utf-8"))
            grid = CellGrid(**grid_payload)
        cell_grid_record = None
        if args.cell_grid is not None:
            cell_grid_record = grid_payload
        rows = []
        for item in predictions.get("predictions", []):
            relative = Path(item["prediction_mask"])
            mask_path = (experiment / relative).resolve()
            try:
                mask_path.relative_to(experiment)
            except ValueError as exc:
                raise ValueError("prediction mask path escapes the experiment directory") from exc
            from PIL import Image
            import numpy as np

            with Image.open(mask_path) as image:
                mask = np.asarray(image.convert("L"), dtype=np.uint8)
            measured = calibrated_geometry_metrics(mask, calibration, cell_grid=grid)
            rows.append({
                "sample_id": item["sample_id"],
                "prediction_mask": str(relative),
                "prediction_mask_sha256": hashlib.sha256(mask_path.read_bytes()).hexdigest(),
                "metrics": measured,
            })
        report = {
            "schema_version": "wameed.phase8-calibrated-mask-report.v1",
            "source_phase7_experiment": str(experiment),
            "calibration_id": calibration["calibration_id"],
            "calibration_record_sha256": calibration["record_sha256"],
            "cell_grid": cell_grid_record,
            "sample_count": len(rows),
            "results": rows,
            "interpretation_limit": (
                "Planar visual geometry only. Dark/defect pixels are not asserted "
                "to be electrically inactive and are not converted into watts."
            ),
        }
        write_json(args.output, report, allow_nan=False)
    except Exception as exc:
        print(f"Calibrated geometry failed: {exc}", file=sys.stderr)
        return 2
    print(f"Calibrated geometry written: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
