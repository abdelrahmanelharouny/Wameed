"""Stage 2c — Busbar & finger structure detection (master §12, ontology A02/A03).

Method (classical, projection-free, tilt-robust) — RETAINED as the reproducible
baseline after the Phase 4.1 robustness review (decision D-013 stands; see
``scripts/experiments/exp_structure_robustness.py`` for the controlled
synthetic comparison):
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

KNOWN ASSUMPTIONS AND FAILURE MODES (Workstream 4.3, documented honestly):
- **Orientation**: components are classified as lines when taller than
  ``min_line_height_frac`` of the image height. Strongly tilted metallization
  (rotated cells) lowers component height and can split one busbar into
  several fragments; the fragment count then rises WITHOUT any crack present.
- **Width variation**: perspective inflation changes widths by local scale;
  the auto width split adapts but borderline lines near the threshold are
  inherently ambiguous.
- **Fragmentation**: connected-component fragmentation has MANY causes
  (cracks, blur, low contrast, warp interpolation). Fragmentation alone is
  NEVER proof of a crack or of an electrical interruption (ontology rule:
  observed structure vs inferred electrical state).
- **Merging**: nearby structures (finger + busbar crossing) can merge into
  one component and distort the width statistics.
- **Low contrast**: the response threshold ``max(response_threshold,
  0.25*tophat.max())`` is image-dependent; very low-contrast metallization on
  a bright background may produce no response at all — reported as zero
  candidates rather than invented.
- **Resolution**: at coarse resolutions fingers approach the pixel scale and
  drop out; at fine scales kernels must be re-scaled (kernel guidance above).

Phase 4.1 additions:
- **Coordinates (Workstream 2.4)**: every component record carries its
  CROP-local bbox (the detector works on cropped cell interiors) restored
  through CELL -> RECTIFIED -> ORIGINAL frames via
  ``coordinates.component_coordinate_record``. Interior-crop offsets are
  accounted explicitly; an ORIGINAL mapping is claimed only when the full
  transformation chain is valid.
- **Detection quality (Workstream 4.4)**: each component is tagged
  ``validated`` (strong response contrast AND full-span geometry),
  ``candidate`` (detected) or ``ambiguous`` (borderline width at the split
  threshold, fragmented, or weak contrast). These are detection-quality
  labels on OBSERVATIONS — they never assert an electrical state.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .coordinates import CoordinateTransform, component_coordinate_record

QUALITY_VALIDATED = "validated"
QUALITY_CANDIDATE = "candidate"
QUALITY_AMBIGUOUS = "ambiguous"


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


def _detection_quality(ratio: float, width_px: int, height_px: int,
                       h_img: int, width_thr: int) -> str:
    """Detection-quality tag on an OBSERVATION (never an electrical inference).

    - ``validated``: response contrast >= 2x threshold AND full-span geometry
      (height >= 0.9 * image height) — a strong, complete observation.
    - ``ambiguous``: width within 1px of the busbar/finger split threshold,
      OR fragmented (height < 0.5 * height), OR weak contrast (< 1.3x).
    - ``candidate``: everything else (detected, unremarkable).
    """
    if ratio >= 2.0 and height_px >= 0.9 * h_img:
        return QUALITY_VALIDATED
    if (abs(width_px - width_thr) <= 1 or height_px < 0.5 * h_img or ratio < 1.3):
        return QUALITY_AMBIGUOUS
    return QUALITY_CANDIDATE


def _quality_summary(lines: list[dict]) -> dict[str, int]:
    return {
        "validated": sum(1 for line in lines if line["detection_quality"] == QUALITY_VALIDATED),
        "candidate": sum(1 for line in lines if line["detection_quality"] == QUALITY_CANDIDATE),
        "ambiguous": sum(1 for line in lines if line["detection_quality"] == QUALITY_AMBIGUOUS),
    }


def detect_metallization(gray: np.ndarray,
                         min_busbar_width_px: int | None = None,
                         tophat_kernel_px: int = 11,
                         min_line_height_frac: float = 0.15,
                         response_threshold: float = 10.0,
                         crop_offset: tuple[int, int] = (0, 0),
                         cell_bbox_rectified: list[int] | None = None,
                         coordinate_transform: CoordinateTransform | None = None) -> dict[str, Any]:
    """Detect busbars + fingers via top-hat response + connected components.

    Phase 4.1: pass ``crop_offset`` (the interior-crop origin within the cell)
    and ``cell_bbox_rectified`` (the host cell's bbox in the rectified image)
    so every component's coordinates are restored through the
    CROP -> CELL -> RECTIFIED frames, plus ``coordinate_transform`` for the
    perspective step to ORIGINAL (claimed only when valid).
    """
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
        component_pixels = tophat[labels == label]
        mean_response = float(component_pixels.mean()) if component_pixels.size else 0.0
        ratio = mean_response / thr if thr > 0 else 0.0
        record = {
            "center_px": [round(float(centroids[label][0]), 1), round(float(centroids[label][1]), 1)],
            "bbox": [x, y, bw, bh],
            "width_px": bw,
            "height_px": bh,
            "area_px": area,
            "mean_response": round(mean_response, 2),
            "response_contrast_ratio": round(ratio, 3),
            "detection_quality": _detection_quality(ratio, bw, bh, h, 0),
        }
        lines.append(record)

    widths = [line["width_px"] for line in lines]
    if min_busbar_width_px is None:
        width_thr, width_note = _auto_width_split(widths)
    else:
        width_thr, width_note = int(min_busbar_width_px), "fixed threshold from config"

    # width threshold is needed inside _detection_quality for ambiguity tagging
    for line in lines:
        line["detection_quality"] = _detection_quality(
            line["response_contrast_ratio"], line["width_px"], line["height_px"], h, width_thr)

    busbars = [line for line in lines if line["width_px"] >= width_thr]
    fingers = [line for line in lines if line["width_px"] < width_thr]
    n_fragments = sum(1 for f in fingers if f["height_px"] < 0.9 * h)

    def _with_coords(line: dict) -> dict:
        """Attach the restored 4-frame coordinate block (Workstream 2.4)."""
        line = dict(line)
        line["coordinates"] = component_coordinate_record(
            bbox_crop=line["bbox"],
            crop_offset=crop_offset,
            cell_bbox_rectified=cell_bbox_rectified,
            transform=coordinate_transform,
        )
        return line

    busbars = [_with_coords(b) for b in busbars]
    fingers = [_with_coords(f) for f in fingers]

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
        "detection_quality_note": ("validated/candidate/ambiguous are detection-quality labels on "
                                   "OBSERVED structures; none of them asserts an electrical state "
                                   "(ontology A02/A03 vs C02/C06)"),
        "coordinate_restoration": {
            "crop_offset": [int(crop_offset[0]), int(crop_offset[1])],
            "cell_bbox_rectified": list(cell_bbox_rectified) if cell_bbox_rectified else None,
            "original_mapping_claimed": bool(
                coordinate_transform is not None and coordinate_transform.is_valid),
        },
        "busbars": {
            "ontology_class": "A02_busbar",
            "n": len(busbars),
            "records": busbars,
            "x_positions_px": bus_centers,
            "spacing": _spacing_stats(bus_centers),
            "quality_summary": _quality_summary(busbars),
        },
        "fingers": {
            "ontology_class": "A03_finger",
            "n": len(fingers),
            "records": fingers,
            "x_positions_px": fing_centers,
            "spacing": _spacing_stats(fing_centers),
            "quality_summary": _quality_summary(fingers),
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
