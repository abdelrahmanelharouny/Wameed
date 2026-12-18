"""Synthetic EL-like image generators with KNOWN ground truth.

Used by tests, benchmarks and the denoise/defect-preservation experiment.
Everything is deterministic per seed. These images are clearly marked as
synthetic (``synthetic: true``) wherever they appear in reports.

Capabilities:
- ``synthetic_cell()``: one cell with busbar/finger pattern, optional thin
  crack (dark line, width px), optional dark inactive patch.
- ``synthetic_module()``: rows x cols module of cells separated by dark gaps,
  busbar/finger pattern per cell, optional crack per cell.
- ``apply_perspective()``: warp by a known homography and return
  (image, corners) so rectification has verifiable ground truth.
"""
from __future__ import annotations

import cv2
import numpy as np


def synthetic_cell(size: int = 300, n_busbars: int = 3, n_fingers: int = 14,
                   base: int = 170, crack: tuple[float, float, float, float] | None = None,
                   dark_patch: tuple[int, int, int, int] | None = None,
                   busbar_half_width: int = 3,
                   seed: int | None = None) -> np.ndarray:
    """One EL-like cell. ``crack`` = (x0, y0, x1, y1) thin dark line in px.

    ``busbar_half_width`` controls busbar thickness (drawn width =
    2*half_width + 1 px); the default keeps the historical 7 px busbars
    (Phase 4.1 Workstream 4.3 uses it for width-variation experiments).
    """
    rng = np.random.default_rng(seed)
    img = np.full((size, size), base, dtype=np.float64)
    img += rng.normal(0, 3.0, img.shape)
    for i in range(n_busbars):                       # wide bright busbars
        x = int((i + 1) * size / (n_busbars + 1))
        img[:, max(0, x - busbar_half_width):x + busbar_half_width + 1] = 225
    for i in range(n_fingers):                       # thin bright fingers
        x = int(i * size / n_fingers)
        img[:, x] = 200
    if crack is not None:
        x0, y0, x1, y1 = crack
        cv2.line(img, (int(x0), int(y0)), (int(x1), int(y1)), color=55.0, thickness=1)
    if dark_patch is not None:
        x0, y0, x1, y1 = dark_patch
        img[y0:y1, x0:x1] = 45
    return np.clip(img, 0, 255).astype(np.uint8)


def synthetic_module(rows: int = 2, cols: int = 3, cell: int = 260, gap: int = 24,
                     margin: int = 30, cracks: dict | None = None,
                     seed: int | None = None) -> np.ndarray:
    """Full module: rows x cols cells separated by dark gaps on a dark frame."""
    rng = np.random.default_rng(seed)
    w = margin * 2 + cols * cell + (cols - 1) * gap
    h = margin * 2 + rows * cell + (rows - 1) * gap
    img = np.full((h, w), 25, dtype=np.float64)
    cracks = cracks or {}
    for r in range(rows):
        for c in range(cols):
            y0 = margin + r * (cell + gap)
            x0 = margin + c * (cell + gap)
            crack = cracks.get((r + 1, c + 1))
            cell_img = synthetic_cell(size=cell, crack=crack, seed=None if seed is None else seed + r * cols + c)
            img[y0:y0 + cell, x0:x0 + cell] = cell_img
    img += rng.normal(0, 1.0, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def apply_perspective(image: np.ndarray, strength: float = 0.10,
                      seed: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Warp ``image`` by a known homography; return (warped, corners).

    The returned corners are the ORIGINAL frame corners' positions in the
    warped image (TL, TR, BR, BL) — the ground truth for rectification.
    """
    h, w = image.shape[:2]
    rng = np.random.default_rng(seed)

    def jitter() -> float:
        return float(rng.uniform(-strength, strength))

    tl = [jitter() * w, jitter() * h]
    tr = [w - jitter() * w, jitter() * h]
    br = [w - jitter() * w, h - jitter() * h]
    bl = [jitter() * w, h - jitter() * h]
    src = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float64)
    dst = np.array([tl, tr, br, bl], dtype=np.float64)
    H, _ = cv2.findHomography(src.reshape(-1, 1, 2), dst.reshape(-1, 1, 2), cv2.RANSAC, 5.0)
    warped = cv2.warpPerspective(image.astype(np.uint8), H, (w, h), flags=cv2.INTER_LINEAR)
    return warped, dst


def synthetic_crack_mask(shape: tuple[int, int], crack: tuple[float, float, float, float],
                         thickness: int = 1, halo: int = 0) -> np.ndarray:
    """Boolean mask for a thin crack line (+ optional dilated halo)."""
    mask = np.zeros(shape, dtype=np.uint8)
    x0, y0, x1, y1 = crack
    cv2.line(mask, (int(x0), int(y0)), (int(x1), int(y1)), color=1, thickness=int(thickness))
    if halo:
        kernel = np.ones((halo, halo), np.uint8)
        mask = cv2.dilate(mask, kernel)
    return mask.astype(bool)
