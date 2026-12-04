#!/usr/bin/env python3
"""Phase 4 benchmarks — latency (P50/P95) and peak memory of the imaging
pipeline on authorized real data + synthetic fixtures (NFR-003 style:
percentiles, never single averages; preview FPS is out of scope here and
never claimed).

What is measured (per master §16.4 honesty: precise definitions, measured):
- T_stage breakdown per pipeline stage (validate/quality/enhance/features/...)
- End-to-end T_pre for one image (validation..features) — labeled as stored-file
  processing; this says NOTHING about camera acquisition rates (NFR-003 rule).
- Peak memory (tracemalloc) for one full-module pipeline run.

Corpora (all authorized + verified):
- ELPV cell-level 300x300 (real files, config elpv.yaml)
- SUPSI EL cell-level ~3MP (real files, config supsi.yaml)
- Synthetic full module 2x3 with perspective (config mock_module.yaml)

Outputs:
  reports/phase4_benchmarks.md
  data/manifests/phase4/benchmarks.json

Usage: python scripts/benchmarks/bench_imaging.py [--elpv-n 60] [--supsi-n 8] [--module-n 20]
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.imaging import ImagingPipeline, load_image, validate_array  # noqa: E402
from wameed.imaging.synthetic import apply_perspective, synthetic_module  # noqa: E402

ELPV_DIR = REPO / "data" / "raw" / "elpv" / "images"
SUPSI_DIR = REPO / "data" / "raw" / "supsi" / "PV_EL_HDR_BW_Test_DB" / "images" / "EL"


def pctl(values: list[float]) -> dict:
    a = np.asarray(values, dtype=np.float64)
    return {"n": len(a), "mean_ms": round(float(a.mean()), 2),
            "p50_ms": round(float(np.percentile(a, 50)), 2),
            "p95_ms": round(float(np.percentile(a, 95)), 2),
            "min_ms": round(float(a.min()), 2), "max_ms": round(float(a.max()), 2)}


def bench_corpus(paths: list[Path], config_path: str, limit: int) -> dict:
    pipe = ImagingPipeline(config_path)
    totals: list[float] = []
    stage_sums: dict[str, list[float]] = {}
    done = 0
    for p in paths[:limit]:
        rep = pipe.run(load_image(p))
        totals.append(rep.total_duration_ms or 0.0)
        for st in rep.stages:
            if st.duration_ms is not None:
                stage_sums.setdefault(st.name, []).append(st.duration_ms)
        done += 1
    return {"config": config_path, "images_processed": done,
            "end_to_end": pctl(totals),
            "per_stage_p50_ms": {k: pctl(v)["p50_ms"] for k, v in stage_sums.items()}}


def bench_module(n: int, seed0: int = 11) -> dict:
    pipe = ImagingPipeline(REPO / "configs" / "imaging" / "mock_module.yaml")
    totals, mems = [], []
    for i in range(n):
        mod = synthetic_module(rows=2, cols=3, seed=seed0 + i)
        warped, _ = apply_perspective(mod, strength=0.08, seed=seed0 + i)
        tracemalloc.start()
        t0 = time.perf_counter()
        rep = pipe.run(validate_array(warped, f"bench_mod_{i}"))
        dt = (time.perf_counter() - t0) * 1000
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        totals.append(dt)
        mems.append(peak / 1e6)
    return {"config": "configs/imaging/mock_module.yaml", "images_processed": n,
            "end_to_end": pctl(totals),
            "peak_memory_mb": {"mean": round(float(np.mean(mems)), 1),
                               "p95": round(float(np.percentile(mems, 95)), 1),
                               "max": round(float(np.max(mems)), 1)},
            "note": "synthetic 882x622 module; stored-array processing only — no camera acquisition claim"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elpv-n", type=int, default=60)
    parser.add_argument("--supsi-n", type=int, default=8)
    parser.add_argument("--module-n", type=int, default=20)
    args = parser.parse_args()

    results: dict = {"date": "2026-12-04", "honesty_note": (
        "All numbers are stored-file processing on the declared corpora. They do NOT "
        "establish real-time capture rates; T_capture/T_ingest belong to Phases 11-12 (NFR-003).")}

    elpv_files = sorted(glob.glob(str(ELPV_DIR / "*.png")))[:args.elpv_n]
    if elpv_files:
        results["elpv_300px"] = bench_corpus([Path(p) for p in elpv_files],
                                             str(REPO / "configs" / "imaging" / "elpv.yaml"),
                                             args.elpv_n)
    if SUPSI_DIR.exists():
        supsi_files = sorted(glob.glob(str(SUPSI_DIR / "*.png")))[:args.supsi_n]
        if supsi_files:
            results["supsi_3mp_el"] = bench_corpus([Path(p) for p in supsi_files],
                                                   str(REPO / "configs" / "imaging" / "supsi.yaml"),
                                                   args.supsi_n)
    results["synthetic_module_2x3"] = bench_module(args.module_n)

    out_dir = REPO / "data" / "manifests" / "phase4"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmarks.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    md = [
        "# Phase 4 Benchmarks — Imaging Pipeline Latency & Memory",
        "",
        "- Date: 2026-12-04 · host: sandbox CPU · numbers = stored-file processing (P50/P95, NFR-003 style)",
        "- **Not** a real-time capture claim: T_capture/T_ingest are Phase 11-12 concerns.",
        "",
        "| Corpus | Config | n | end-to-end P50 (ms) | P95 (ms) | per-stage P50 (ms) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key in ("elpv_300px", "supsi_3mp_el", "synthetic_module_2x3"):
        r = results.get(key)
        if not r:
            continue
        stages = ", ".join(f"{k}:{v}" for k, v in r.get("per_stage_p50_ms", {}).items()) or "-"
        mem = f" · mem p95 {r['peak_memory_mb']['p95']}MB" if "peak_memory_mb" in r else ""
        md.append(f"| {key} | `{r['config'].split('/')[-1]}` | {r['images_processed']} | "
                  f"{r['end_to_end']['p50_ms']} | {r['end_to_end']['p95_ms']} | {stages}{mem} |")

    md += ["", "## Reading",
           "- Cell-level quality+features on 300px cells runs in low milliseconds; SUPSI ~3MP dominates by pixels.",
           "- Full-module path (rectify+grid+structures+cell features) is the heaviest and is the Phase 12 "
           "optimization target, not a current real-time claim.",
           "", results["honesty_note"]]
    (REPO / "reports" / "phase4_benchmarks.md").write_text("\n".join(md), encoding="utf-8")

    for key in ("elpv_300px", "supsi_3mp_el", "synthetic_module_2x3"):
        r = results.get(key)
        if r:
            mem = f" mem_p95={r['peak_memory_mb']['p95']}MB" if "peak_memory_mb" in r else ""
            print(f"{key}: n={r['images_processed']} p50={r['end_to_end']['p50_ms']}ms "
                  f"p95={r['end_to_end']['p95_ms']}ms{mem}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
