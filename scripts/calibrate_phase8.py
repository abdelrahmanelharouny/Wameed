#!/usr/bin/env python3
"""Build a traceable Phase 8 planar pixel-to-mm calibration artifact."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.geometry.calibration import fit_planar_calibration, save_calibration  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control_points_json", type=Path)
    parser.add_argument("--output", type=Path, default=REPO / "model_artifacts/phase8/calibration.json")
    args = parser.parse_args()
    try:
        payload = json.loads(args.control_points_json.read_text(encoding="utf-8"))
        record = fit_planar_calibration(
            payload["pixel_points"],
            payload["physical_points_mm"],
            check_pixel_points=payload["check_pixel_points"],
            check_physical_points_mm=payload["check_physical_points_mm"],
            image_shape_hw=payload["image_shape_hw"],
            source_image_sha256=payload["source_image_sha256"],
            reference_description=payload["reference_description"],
            coordinate_frame=payload.get("coordinate_frame", "module_plane_mm"),
            max_rms_error_mm=float(payload.get("max_rms_error_mm", 0.50)),
            max_check_error_mm=float(payload.get("max_check_error_mm", 0.75)),
            target_uncertainty_mm=float(payload.get("target_uncertainty_mm", 0.0)),
            distortion_correction_id=payload.get("distortion_correction_id"),
        )
        path = save_calibration(record, args.output)
    except Exception as exc:
        print(f"Phase 8 calibration failed: {exc}", file=sys.stderr)
        return 2
    print(f"Calibration accepted: {record['calibration_id']}")
    print(f"RMS reprojection error: {record['quality']['rms_reprojection_error_mm']:.4f} mm")
    print(f"Saved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
