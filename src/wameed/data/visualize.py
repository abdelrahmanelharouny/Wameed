"""Lightweight PIL-only visualization utilities (Phase 3).

Used for dataset QA: annotation overlays, box drawing, class distribution
bars, contact sheets. Deliberately dependency-light (no matplotlib) so the
data-validation pipeline runs anywhere.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw


def load_image(path: Path | str) -> Image.Image:
    img = Image.open(path)
    img.load()
    return img


def overlay_mask(image: Image.Image, mask: Image.Image, color=(255, 0, 0), alpha: float = 0.45) -> Image.Image:
    """Blend a binary/multi-value mask over an image (nonzero = highlighted)."""
    if image.size != mask.size:
        raise ValueError(f"image {image.size} and mask {mask.size} differ")
    base = image.convert("RGBA")
    tint = Image.new("RGBA", base.size, color + (0,))
    mask_l = mask.convert("L")
    tint.putalpha(mask_l.point(lambda v: int(255 * alpha) if v > 0 else 0))
    return Image.alpha_composite(base, tint).convert("RGB")


def draw_box(image: Image.Image, box: Sequence[int], color=(0, 255, 0), label: str | None = None) -> Image.Image:
    out = image.convert("RGB").copy()
    d = ImageDraw.Draw(out)
    x0, y0, x1, y1 = box
    d.rectangle([x0, y0, x1, y1], outline=color, width=2)
    if label:
        d.text((x0 + 2, max(0, y0 - 12)), label, fill=color)
    return out


def class_distribution_chart(counts: dict[str, int], width: int = 640, height: int = 320,
                             color=(40, 90, 170)) -> Image.Image:
    """Minimal bar chart of class counts (PIL-drawn; no matplotlib dependency)."""
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    if not counts:
        d.text((10, 10), "no data", fill="black")
        return img
    items = list(counts.items())
    n = len(items)
    max_v = max(v for _, v in items) or 1
    left, top, bottom = 60, 20, height - 30
    bar_w = (width - left - 20) / n
    for i, (label, value) in enumerate(items):
        h = (bottom - top) * (value / max_v)
        x0 = left + i * bar_w
        d.rectangle([x0, bottom - h, x0 + bar_w * 0.85, bottom], fill=color)
        d.text((x0 + 2, bottom + 6), str(label)[:12], fill="black")
        d.text((x0 + 2, bottom - h - 12), str(value), fill="black")
    return img


def sample_grid(images: Sequence[Image.Image], cols: int = 4, cell: int = 128) -> Image.Image:
    """Contact sheet of sample thumbnails for quick visual review."""
    if not images:
        raise ValueError("no images provided")
    rows = math.ceil(len(images) / cols)
    sheet = Image.new("RGB", (cols * cell, rows * cell), "black")
    for i, im in enumerate(images):
        thumb = im.convert("RGB")
        thumb.thumbnail((cell, cell))
        x = (i % cols) * cell + (cell - thumb.width) // 2
        y = (i // cols) * cell + (cell - thumb.height) // 2
        sheet.paste(thumb, (x, y))
    return sheet
