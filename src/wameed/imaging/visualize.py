"""Phase 4 visualization: QA panels for imaging pipeline outputs (PIL-only).

All functions return NEW RGB PIL images; they never modify inputs. Panels are
for human review/debugging only — numeric evidence lives in the reports.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw


def grid_overlay(gray_or_rgb: np.ndarray, cells: list[dict],
                 show_labels: bool = True) -> Image.Image:
    """Draw extracted-cell bboxes + ids on a copy of the (rectified) image."""
    if gray_or_rgb.ndim == 2:
        base = Image.fromarray(gray_or_rgb.astype(np.uint8)).convert("RGB")
    else:
        base = Image.fromarray(gray_or_rgb.astype(np.uint8))
    d = ImageDraw.Draw(base)
    for cell in cells:
        x0, y0, x1, y1 = cell["bbox_rectified"]
        color = (255, 80, 80) if cell.get("edge_touching") else (80, 220, 80)
        d.rectangle([x0, y0, x1, y1], outline=color, width=2)
        if show_labels:
            d.text((x0 + 3, y0 + 3), str(cell["cell_id"]), fill=color)
    return base


def structure_overlay(gray: np.ndarray, busbar_x: list[float], finger_x: list[float]) -> Image.Image:
    """Vertical guide lines for busbar (blue) / finger (orange) x-positions."""
    base = Image.fromarray(gray.astype(np.uint8)).convert("RGB")
    d = ImageDraw.Draw(base)
    h = base.height
    for x in busbar_x:
        d.line([(x, 0), (x, h)], fill=(60, 120, 255), width=2)
    for x in finger_x:
        d.line([(x, 0), (x, h)], fill=(255, 170, 40), width=1)
    return base


def before_after_panel(before: np.ndarray, after: np.ndarray, labels=("original", "processed")) -> Image.Image:
    """Side-by-side panel (shared scale) for enhancement comparisons."""
    b = np.asarray(before, dtype=np.float64)
    a = np.asarray(after, dtype=np.float64)
    lo = min(b.min(), a.min())
    hi = max(b.max(), a.max())
    rng = max(hi - lo, 1e-9)

    def _norm(arr: np.ndarray) -> np.ndarray:
        return ((arr - lo) / rng * 255).astype(np.uint8)

    left = Image.fromarray(_norm(b)).convert("RGB")
    right = Image.fromarray(_norm(a)).convert("RGB")
    panel = Image.new("RGB", (left.width * 2 + 12, left.height + 18), "white")
    panel.paste(left, (0, 18))
    panel.paste(right, (left.width + 12, 18))
    d = ImageDraw.Draw(panel)
    d.text((4, 2), str(labels[0]), fill="black")
    d.text((left.width + 16, 2), str(labels[1]), fill="black")
    return panel


def quality_panel(quality: dict) -> Image.Image:
    """Text panel summarizing the quality-gate verdict (FR-004 evidence view)."""
    img = Image.new("RGB", (420, 150), "white")
    d = ImageDraw.Draw(img)
    status = quality.get("status", "?")
    color = {"PASS": (30, 160, 60), "WARN": (220, 150, 0),
             "RETAKE": (220, 40, 40), "UNSUPPORTED_INPUT": (120, 40, 160)}.get(status, (0, 0, 0))
    d.text((10, 8), f"quality: {status}", fill=color)
    metrics = quality.get("metrics", {})
    rows = [
        f"saturation_ratio      {metrics.get('saturation_ratio', '-')}",
        f"underexposure_ratio   {metrics.get('underexposure_ratio', '-')}",
        f"blur (laplacian var)  {metrics.get('blur_score_laplacian_var', '-')}",
        f"snr_proxy             {metrics.get('snr_proxy', '-')}",
        f"border_ring_mean      {metrics.get('ambient_border_ring_mean', '-')}",
    ]
    for i, row in enumerate(rows):
        d.text((10, 30 + i * 16), row, fill="black")
    for i, reason in enumerate(quality.get("reasons", [])[:3]):
        d.text((230, 30 + i * 16), ("- " + reason)[:60], fill=(150, 30, 30))
    return img
