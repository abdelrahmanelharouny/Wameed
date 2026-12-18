#!/usr/bin/env python3
"""Deterministic synthetic timing and failure-envelope benchmark for imaging stages."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.imaging.geometry import detect_module_boundary, rectify  # noqa: E402
from wameed.imaging.grid import detect_cell_grid  # noqa: E402
from wameed.imaging.quality import assess_quality  # noqa: E402
from wameed.imaging.structures import detect_metallization  # noqa: E402
from wameed.imaging.synthetic import apply_perspective, synthetic_cell, synthetic_module  # noqa: E402


def _timed(callable_, repeats: int) -> dict:
    durations = []
    last_result = None
    for _ in range(repeats):
        started = time.perf_counter()
        last_result = callable_()
        durations.append((time.perf_counter() - started) * 1000.0)
    return {
        "repeats": repeats,
        "p50_ms": round(float(np.percentile(durations, 50)), 3),
        "p95_ms": round(float(np.percentile(durations, 95)), 3),
        "min_ms": round(min(durations), 3),
        "max_ms": round(max(durations), 3),
        "last_result_summary": last_result,
    }


def run_benchmark(repeats: int = 7, sizes: tuple[int, ...] = (300, 600, 1200)) -> dict:
    rows = []
    for size in sizes:
        image = synthetic_cell(size=size, n_busbars=3, n_fingers=max(12, size // 22), seed=4300 + size)
        rows.append({
            "case": f"cell_{size}px",
            "synthetic": True,
            "quality": _timed(
                lambda: (
                    lambda result: {
                        "status": result.status,
                        "threshold_source": result.threshold_source,
                    }
                )(assess_quality(image)),
                repeats,
            ),
            "metallization": _timed(
                lambda: (
                    lambda result: {
                        "busbars": result["busbars"]["n"],
                        "fingers": result["fingers"]["n"],
                        "ambiguous_busbars": result["busbars"]["quality_summary"]["ambiguous"],
                        "ambiguous_fingers": result["fingers"]["quality_summary"]["ambiguous"],
                    }
                )(detect_metallization(image)),
                repeats,
            ),
        })

    module = synthetic_module(rows=2, cols=3, cell=260, seed=444)
    warped, _ = apply_perspective(module, strength=0.08, seed=45)

    def geometry_case() -> dict:
        boundary = detect_module_boundary(warped)
        if not boundary["found"]:
            return {"boundary_found": False, "grid_accepted": False}
        corrected = rectify(warped, boundary["corners"], (900, 600))
        grid = detect_cell_grid(
            corrected["image"], expected_rows=2, expected_cols=3, min_cell_size_px=60
        )
        return {
            "boundary_found": True,
            "boundary_area_fraction": round(float(boundary["area_fraction"]), 5),
            "homography_corner_fit_residual_px": corrected["homography"]["max_reprojection_error_px"],
            "grid_accepted": bool(grid["found"]),
            "grid_reason_codes": grid.get("reason_codes", []),
        }

    rows.append({
        "case": "warped_module_2x3_900x600",
        "synthetic": True,
        "geometry_grid": _timed(geometry_case, repeats),
    })
    return {
        "schema_version": "wameed.phase4.3.synthetic-benchmark.v1",
        "synthetic": True,
        "real_data_acceptance": False,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
        },
        "repeats": repeats,
        "seed_policy": "fixed per image size and geometry fixture",
        "cases": rows,
        "interpretation": (
            "Timing and behavior are synthetic regression evidence only. "
            "They do not substitute for camera, ELPV/SUPSI, or real-module validation."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase4.3_synthetic_benchmark.json"))
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--sizes", type=int, nargs="+", default=[300, 600, 1200])
    args = parser.parse_args()
    if args.repeats < 1 or any(size < 64 for size in args.sizes):
        parser.error("--repeats must be positive and each --sizes value must be >=64")
    report = run_benchmark(args.repeats, tuple(args.sizes))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(args.output.suffix + ".tmp")
    temp.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")
    temp.replace(args.output)
    print(json.dumps({
        "output": str(args.output),
        "cases": len(report["cases"]),
        "synthetic_only": report["synthetic"],
        "real_data_acceptance": report["real_data_acceptance"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
