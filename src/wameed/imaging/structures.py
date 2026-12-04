"""Stage 2c — Busbar & finger structure detection (master §12, ontology A02/A03).

Method (classical, projection-free, tilt-robust):
1. **White top-hat** with a square kernel LARGER than the busbar width —
   thin bright structures (busbars AND fingers) pop out against the local
   background regardless of a small line tilt (a tilted line is still locally
   bright everywhere along it, unlike a column projection which smears tilt).
2. **Connected components** on the top-hat response.
3. **Width classification**: tall components (height >= ``min_line_height_frac``
   of the image) wider than ``min_busbar_width_px`` = busbars (A02); narrower
   = fingers (A03). Fragment counts are reported honestly — a finger broken
   by a crack appears as several shorter components (that is C02 *evidence*,
   reported as an observation only; C02/C06 assertions stay out of scope).

Width split: ``min_busbar_width_px=None`` (recommended) derives the busbar/
finger width threshold from the largest gap in the width distribution of tall
components — perspective warps inflate thin-line widths by scale-dependent
factors, so a fixed pixel width does not transfer between datasets (D-013).

Kernel guidance: ``tophat_kernel_px`` must exceed the busbar width at the
image's scale (e.g., 11 for ~300 px cells with ~7 px busbars; 41 for ~3000 px
SUPSI images with ~30 px busbars).
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _spacing_stats(centers: list[float]) -> dict[str, Any] | None:
    if len(centers) < 2:
        return None
    diffs = np.diff(sorted(centers))
    mean = float(diffs.mean())
    return {
        "mean": round(mean, 2),
        "std": round(float(diffs.std()), 2),
        "consistent": bool(mean > 0 and diffs.std() <= 0.2 * mean),
    }


def _auto_width_split(widths: list[int], fallback: int = 4) -> tuple[int, str]:
    """Data-driven busbar/finger width threshold: largest gap in the width
    distribution of tall components. Returns (threshold_px, method_note)."""
    uniq = sorted(set(widths))
    if len(uniq) < 2:
        return fallback, "auto: single width class; fallback used"
    gaps = [(b - a, (a + b) / 2) for a, b in zip(uniq, uniq[1:])]
    gap, mid = max(gaps, key=lambda g: g[0])
    return int(round(mid)), f"auto: largest width gap {gap}px -> threshold {int(round(mid))}px"


def detect_metallization(gray: np.ndarray,
                         min_busbar_width_px: int | None = None,
                         tophat_kernel_px: int = 11,
                         min_line_height_frac: float = 0.15,
                         response_threshold: float = 10.0) -> dict[str, Any]:
    """Detect busbars + fingers via top-hat response + connected components."""
    img = gray.astype(np.uint8)
    h, w = img.shape[:2]
    k = max(3, int(tophat_kernel_px) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    tophat = cv2.morphologyEx(img, cv2.MORPH_TOPHAT, kernel)

    thr = max(float(response_threshold), 0.25 * float(tophat.max()))
    resp_bin = (tophat > thr).astype(np.uint8)
    n_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(resp_bin, connectivity=8)

    min_height = int(min_line_height_frac * h)
    lines: list[dict] = []
    for label in range(1, n_labels):
        x, y, bw, bh, area = (int(v) for v in stats[label])
        if bh < min_height or area < 6:
            continue
        lines.append({
            "center_px": [round(float(centroids[label][0]), 1), round(float(centroids[label][1]), 1)],
            "bbox": [x, y, bw, bh],
            "width_px": bw,
            "height_px": bh,
            "area_px": area,
        })

    widths = [line["width_px"] for line in lines]
    if min_busbar_width_px is None:
        width_thr, width_note = _auto_width_split(widths)
    else:
        width_thr, width_note = int(min_busbar_width_px), "fixed threshold from config"

    busbars = [line for line in lines if line["width_px"] >= width_thr]
    fingers = [line for line in lines if line["width_px"] < width_thr]
    n_fragments = sum(1 for f in fingers if f["height_px"] < 0.9 * h)

    bus_centers = [b["center_px"][0] for b in busbars]
    fing_centers = [f["center_px"][0] for f in fingers]
    return {
        "observed": True,
        "method": "white top-hat + connected components + width classification (projection-free)",
        "orientation_assumption": "metallization lines longer than "
                                  f"{min_line_height_frac:.0%} of image height",
        "tophat_kernel_px": int(k),
        "response_threshold": round(thr, 2),
        "min_busbar_width_px": width_thr,
        "width_split_note": width_note,
        "n_line_components": len(lines),
        "busbars": {
            "ontology_class": "A02_busbar",
            "n": len(busbars),
            "records": busbars,
            "x_positions_px": bus_centers,
            "spacing": _spacing_stats(bus_centers),
        },
        "fingers": {
            "ontology_class": "A03_finger",
            "n": len(fingers),
            "records": fingers,
            "x_positions_px": fing_centers,
            "spacing": _spacing_stats(fing_centers),
            "n_short_fragments": n_fragments,
            "note": ("candidates only; short fragments hint at interruptions (C02 evidence) "
                     "but C02/C06 assertions require Phase 9 topology analysis"),
        },
    }


def detect_busbars(gray: np.ndarray, min_busbar_width_px: int | None = None,
                   tophat_kernel_px: int = 11) -> dict[str, Any]:
    """Busbar-only view of :func:`detect_metallization` (A02)."""
    res = detect_metallization(gray, min_busbar_width_px=min_busbar_width_px,
                               tophat_kernel_px=tophat_kernel_px)
    return {"observed": True, "ontology_class": "A02_busbar",
            "method": res["method"], "orientation_assumption": res["orientation_assumption"],
            **res["busbars"]}


def detect_fingers(gray: np.ndarray, busbar_positions: list[int] | None = None,
                   tophat_kernel_px: int = 11) -> dict[str, Any]:
    """Finger-only view of :func:`detect_metallization` (A03).

    ``busbar_positions`` is accepted for interface compatibility; separation
    is handled by width classification internally.
    """
    res = detect_metallization(gray, tophat_kernel_px=tophat_kernel_px)
    return {"observed": True, "ontology_class": "A03_finger",
            "method": res["method"], "orientation_assumption": res["orientation_assumption"],
            **res["fingers"]}
