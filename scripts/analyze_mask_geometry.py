"""Compute traceable geometry metrics for a binary defect-region mask."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from wameed.geometry import PixelScale, geometry_metrics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mask", type=Path, help="Path to a single binary defect mask.")
    parser.add_argument("--mm-per-pixel-x", type=float)
    parser.add_argument("--mm-per-pixel-y", type=float)
    parser.add_argument("--calibration-id")
    parser.add_argument("--calibration-source", default="operator-supplied-calibration")
    parser.add_argument("--uncertainty-x", type=float, default=0.0)
    parser.add_argument("--uncertainty-y", type=float, default=0.0)
    parser.add_argument("--output", type=Path)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if (args.mm_per_pixel_x is None) != (args.mm_per_pixel_y is None):
        parser.error("provide both --mm-per-pixel-x and --mm-per-pixel-y")
    if args.mm_per_pixel_x is not None and not args.calibration_id:
        parser.error("--calibration-id is required when physical scale is supplied")
    if args.mm_per_pixel_x is None and args.calibration_id:
        parser.error("--calibration-id cannot be used without a physical pixel scale")

    with Image.open(args.mask) as image:
        mask = np.asarray(image.convert("L"), dtype=np.uint8)
    scale = None
    if args.mm_per_pixel_x is not None:
        scale = PixelScale(
            mm_per_pixel_x=args.mm_per_pixel_x,
            mm_per_pixel_y=args.mm_per_pixel_y,
            calibration_id=args.calibration_id,
            source=args.calibration_source,
            uncertainty_x_mm_per_pixel=args.uncertainty_x,
            uncertainty_y_mm_per_pixel=args.uncertainty_y,
        )
    result = geometry_metrics(mask, pixel_scale=scale)
    payload = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(payload + "\n", encoding="utf-8")
        temporary.replace(args.output)
    else:
        print(payload)


if __name__ == "__main__":
    main()
