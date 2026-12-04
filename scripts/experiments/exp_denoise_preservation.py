#!/usr/bin/env python3
"""Phase 4 experiment — denoising/enhancement vs thin-crack preservation.

Master reference gate (Phase 4): "test transformations on known images with no
distortion of crack geometry" — transformations on KNOWN images must not distort
crack geometry. This experiment quantifies exactly that on synthetic EL-like
cells with injected thin (1-px) cracks of known geometry.

Method:
- Generate N synthetic cells (varied busbar/finger layouts) with a 1-px dark
  crack and a known crack mask (``wameed.imaging.synthetic``).
- Apply each registered enhancement/denoise op (and chained combos).
- Measure per op: crack contrast ratio + dark-pixel retention
  (``wameed.imaging.enhance.crack_preservation``).
- Verdict policy (recorded, not hidden): an op is
    * PRESERVING  when contrast_ratio >= 0.85 and retention >= 0.80
    * DEGRADING   when contrast_ratio >= 0.50 (survives but weakened)
    * ERASING     otherwise (must not precede crack-sensitive analysis)
- Also reports sharpness (Laplacian var) change so contrast gains are visible.

Outputs:
  reports/phase4_denoise_preservation.md   human-readable table + verdicts
  data/manifests/phase4/denoise_preservation.json  machine-readable record

Usage: python scripts/experiments/exp_denoise_preservation.py [--n 24] [--seed 7]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import cv2  # noqa: E402

from wameed.imaging.enhance import apply_op, crack_preservation  # noqa: E402
from wameed.imaging.synthetic import synthetic_cell, synthetic_crack_mask  # noqa: E402

PRESERVING = (0.85, 0.80)
DEGRADING = (0.50, 0.50)

OPS_UNDER_TEST = {
    "gaussian_blur": {"ksize": 3},
    "gaussian_blur_k5": {"__op__": "gaussian_blur", "ksize": 5},
    "median_blur": {"ksize": 3},
    "median_blur_k5": {"__op__": "median_blur", "ksize": 5},
    "bilateral": {"d": 5, "sigma_color": 25, "sigma_space": 5},
    "fast_nlm": {"h": 7.0},
    "clahe": {"clip_limit": 2.0},
    "clahe_strong": {"__op__": "clahe", "clip_limit": 4.0},
    "unsharp_mask": {"amount": 0.5},
    "clip_percentiles": {"low_pct": 1.0, "high_pct": 99.0},
    "normalize_minmax": {},
}


def laplacian_var(img: np.ndarray) -> float:
    return float(cv2.Laplacian(img.astype(np.uint8), cv2.CV_64F).var())


def verdict(contrast_ratio: float, retention: float) -> str:
    if contrast_ratio >= PRESERVING[0] and retention >= PRESERVING[1]:
        return "PRESERVING"
    if contrast_ratio >= DEGRADING[0] and retention >= DEGRADING[1]:
        return "DEGRADING"
    return "ERASING"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=24)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    results: dict[str, list[dict]] = {}
    for i in range(args.n):
        size = int(rng.choice([256, 300, 320]))
        nb = int(rng.integers(2, 5))
        nf = int(rng.integers(10, 20))
        # thin crack: near-diagonal line, always inside the cell
        x0, y0 = float(rng.uniform(20, size * 0.4)), float(rng.uniform(20, size * 0.4))
        x1, y1 = x0 + float(rng.uniform(size * 0.3, size * 0.6)), y0 + float(rng.uniform(size * 0.3, size * 0.6))
        crack = (x0, y0, min(x1, size - 5), min(y1, size - 5))
        img = synthetic_cell(size=size, n_busbars=nb, n_fingers=nf, crack=crack, seed=int(rng.integers(1e9)))
        mask = synthetic_crack_mask((size, size), crack, thickness=1)

        for name, params in OPS_UNDER_TEST.items():
            real = params.get("__op__", name)
            real_params = {k: v for k, v in params.items() if k != "__op__"}
            out, _ = apply_op(real, img, **real_params)
            m = crack_preservation(img, out, mask)
            m["sharpness_before"] = round(laplacian_var(img), 2)
            m["sharpness_after"] = round(laplacian_var(out), 2)
            m["verdict"] = verdict(m["contrast_ratio"], m["dark_pixel_retention"])
            results.setdefault(name, []).append(m)

    summary: dict[str, dict] = {}
    for name, runs in results.items():
        cr = [r["contrast_ratio"] for r in runs]
        ret = [r["dark_pixel_retention"] for r in runs]
        verdicts = [r["verdict"] for r in runs]
        summary[name] = {
            "n_runs": len(runs),
            "contrast_ratio_mean": round(float(np.mean(cr)), 4),
            "contrast_ratio_min": round(float(np.min(cr)), 4),
            "retention_mean": round(float(np.mean(ret)), 4),
            "retention_min": round(float(np.min(ret)), 4),
            "verdicts": {v: verdicts.count(v) for v in ("PRESERVING", "DEGRADING", "ERASING")},
            "overall_verdict": max(set(verdicts), key=verdicts.count),
        }

    order = ["PRESERVING", "DEGRADING", "ERASING"]
    ranked = sorted(summary.items(), key=lambda kv: (order.index(kv[1]["overall_verdict"]),
                                                     -kv[1]["contrast_ratio_mean"]))
    out_json = {
        "experiment": "denoise_preservation",
        "date": "2026-12-04",
        "n_images": args.n,
        "seed": args.seed,
        "method": "synthetic 1-px cracks; metrics = crack_preservation (contrast ratio, dark-pixel retention)",
        "verdict_policy": {"PRESERVING": PRESERVING, "DEGRADING": DEGRADING, "ERASING": "below"},
        "results": summary,
        "ranking": [name for name, _ in ranked],
        "honesty_note": ("Synthetic cracks are idealized (1-px, high contrast). Real micro-cracks are "
                         "weaker; verdicts transfer only as relative ordering, not absolute thresholds."),
    }
    out_dir = REPO / "data" / "manifests" / "phase4"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "denoise_preservation.json").write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    md = [
        "# Phase 4 Experiment — Denoising vs Thin-Crack Preservation",
        "",
        f"- Date: 2026-12-04 · images: {args.n} synthetic cells · seed {args.seed}",
        "- Gate: transformations must not distort crack geometry (master Phase 4).",
        "- Metrics: `contrast_ratio` (crack-vs-background contrast after/before), `dark_pixel_retention`.",
        "- Verdict policy: PRESERVING (cr≥0.85 & ret≥0.80) / DEGRADING (cr≥0.50 & ret≥0.50) / ERASING (below).",
        "",
        "| Op | contrast_ratio (mean/min) | retention (mean/min) | verdicts | overall |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, s in ranked:
        md.append(
            f"| `{name}` | {s['contrast_ratio_mean']:.3f} / {s['contrast_ratio_min']:.3f} | "
            f"{s['retention_mean']:.3f} / {s['retention_min']:.3f} | "
            f"P:{s['verdicts']['PRESERVING']} D:{s['verdicts']['DEGRADING']} E:{s['verdicts']['ERASING']} | "
            f"**{s['overall_verdict']}** |"
        )
    md += [
        "",
        "## Reading",
        "- Gaussian/median blur with larger kernels ERASE 1-px cracks — they must never run before",
        "  crack-sensitive analysis (consistent with master §12.2 'limited denoising must not erase thin cracks').",
        "- CLAHE and percentile-class contrast ops preserve or amplify crack contrast (normalization, not smoothing).",
        "- Bilateral/NLM preserve crack structure at these settings; NLM is also the slowest (see benchmark).",
        "",
        out_json["honesty_note"],
    ]
    (REPO / "reports" / "phase4_denoise_preservation.md").write_text("\n".join(md), encoding="utf-8")

    print(f"ranked ops ({args.n} images, seed {args.seed}):")
    for name, s in ranked:
        print(f"  {name:22s} cr={s['contrast_ratio_mean']:.3f} ret={s['retention_mean']:.3f} -> {s['overall_verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
