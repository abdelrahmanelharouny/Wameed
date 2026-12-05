"""Stage 1 — Enhancement & denoising operations (master §12.2).

Design rules implemented:
- Every operation is a pure function: it returns a NEW array and an operation
  record (name, parameters). The source image is never modified or replaced
  (master §12.2 "Wameed keeps the source image and does not replace it").
- Operations are registered by name so a YAML pipeline config can select them.
- Thin-crack preservation is a first-class concern: ``crack_preservation``
  measures how much of a known thin dark line survives each op (used by the
  Phase 4 ablation experiment; master gate: "do not distort crack geometry").

Phase 4.1 (Workstream 1.1, D-014):
- ``validate_ops`` validates an enhancement op list BEFORE processing starts
  (fail fast at pipeline construction — unknown ops surface there, never
  mid-run).
- ``array_characteristics`` records the input/output characteristics
  (shape/dtype/min/max/mean/std) of every op so the enhancement chain is
  reproducible from the report (the Phase 4 defect: the enhanced image was
  computed, recorded, and then DISCARDED — downstream stages kept consuming
  the un-enhanced source).
"""
from __future__ import annotations

import time
from typing import Callable

import cv2
import numpy as np

# ---------------------------------------------------------------- registry
OPS: dict[str, Callable[..., np.ndarray]] = {}


def register_op(name: str):
    def deco(fn):
        OPS[name] = fn
        return fn
    return deco


# ---------------------------------------------------------------- helpers
def validate_ops(ops: list) -> list[tuple[str, dict]]:
    """Validate an enhancement op list BEFORE processing starts (fail fast).

    Accepts the YAML config shapes (``["op_name"]`` or ``[{"op": name,
    "params": {...}}]``) and raises ``KeyError`` listing every unknown op so
    misconfiguration surfaces at pipeline construction, not mid-run.
    Returns the normalized [(name, params), ...] list.
    """
    normalized: list[tuple[str, dict]] = []
    unknown: list[str] = []
    for op in ops or []:
        name = op["op"] if isinstance(op, dict) else str(op)
        params = op.get("params", {}) if isinstance(op, dict) else {}
        if name not in OPS:
            unknown.append(name)
        normalized.append((name, dict(params or {})))
    if unknown:
        raise KeyError(f"unknown enhancement op(s) {unknown} (available: {sorted(OPS)})")
    return normalized


def array_characteristics(arr: np.ndarray) -> dict:
    """Input/output characteristics of a working image (Workstream 1.1 record)."""
    a = np.asarray(arr)
    return {
        "shape": [int(d) for d in a.shape[:2]],
        "dtype": str(a.dtype),
        "min": round(float(a.min()), 3),
        "max": round(float(a.max()), 3),
        "mean": round(float(a.mean()), 3),
        "std": round(float(a.std()), 3),
    }


def apply_op(name: str, gray: np.ndarray, **params) -> tuple[np.ndarray, dict]:
    """Apply a registered op; returns (new_array, record). Raises on unknown op."""
    if name not in OPS:
        raise KeyError(f"unknown enhancement op '{name}' (available: {sorted(OPS)})")
    t0 = time.perf_counter()
    out = OPS[name](gray, **params)
    record = {
        "op": name,
        "params": {k: v for k, v in params.items()},
        "duration_ms": round((time.perf_counter() - t0) * 1000, 3),
        "changed_pixels_ratio": float((np.asarray(out) != gray).mean()),
    }
    return out, record


# ------------------------------------------------------------ normalisation
@register_op("normalize_minmax")
def normalize_minmax(gray: np.ndarray, out_range=(0, 255)) -> np.ndarray:
    lo, hi = float(gray.min()), float(gray.max())
    if hi <= lo:
        return np.zeros_like(gray)
    scaled = (gray.astype(np.float64) - lo) / (hi - lo)
    return (scaled * (out_range[1] - out_range[0]) + out_range[0]).astype(np.uint8)


@register_op("clip_percentiles")
def clip_percentiles(gray: np.ndarray, low_pct: float = 1.0, high_pct: float = 99.0) -> np.ndarray:
    """Percentile stretch — fixed, recorded normalization (master §12.2)."""
    lo, hi = np.percentile(gray, [low_pct, high_pct])
    if hi <= lo:
        return gray.astype(np.uint8).copy()
    scaled = np.clip((gray.astype(np.float64) - lo) / (hi - lo), 0, 1)
    return (scaled * 255).astype(np.uint8)


# ------------------------------------------------------------------ CLAHE
@register_op("clahe")
def clahe(gray: np.ndarray, clip_limit: float = 2.0, tile_grid_size: int = 8) -> np.ndarray:
    """Local contrast enhancement (master §12.2 'CLAHE to locally improve contrast')."""
    engine = cv2.createCLAHE(clipLimit=float(clip_limit),
                             tileGridSize=(int(tile_grid_size), int(tile_grid_size)))
    return engine.apply(gray.astype(np.uint8))


# ---------------------------------------------------------------- filters
@register_op("gaussian_blur")
def gaussian_blur(gray: np.ndarray, ksize: int = 3, sigma: float = 0.0) -> np.ndarray:
    k = int(ksize) | 1  # force odd
    return cv2.GaussianBlur(gray.astype(np.uint8), (k, k), sigmaX=float(sigma))


@register_op("median_blur")
def median_blur(gray: np.ndarray, ksize: int = 3) -> np.ndarray:
    k = int(ksize) | 1
    return cv2.medianBlur(gray.astype(np.uint8), k)


@register_op("bilateral")
def bilateral(gray: np.ndarray, d: int = 5, sigma_color: float = 25.0, sigma_space: float = 5.0) -> np.ndarray:
    """Edge-preserving smoothing candidate (master §12.2)."""
    return cv2.bilateralFilter(gray.astype(np.uint8), int(d), float(sigma_color), float(sigma_space))


@register_op("fast_nlm")
def fast_nlm(gray: np.ndarray, h: float = 7.0, search_window: int = 21, template_window: int = 7) -> np.ndarray:
    """Non-local means (slow; benchmark before any production use)."""
    return cv2.fastNlMeansDenoising(gray.astype(np.uint8), None, float(h),
                                    int(template_window), int(search_window))


@register_op("unsharp_mask")
def unsharp_mask(gray: np.ndarray, amount: float = 0.5, ksize: int = 5) -> np.ndarray:
    k = int(ksize) | 1
    blurred = cv2.GaussianBlur(gray.astype(np.float64), (k, k), 0)
    return np.clip(gray.astype(np.float64) + float(amount) * (gray.astype(np.float64) - blurred),
                   0, 255).astype(np.uint8)


# ------------------------------------------------- crack-preservation metric
def crack_preservation(original: np.ndarray, processed: np.ndarray,
                       crack_mask: np.ndarray) -> dict:
    """How much of a known thin-crack structure survives an operation.

    ``crack_mask``: boolean array marking thin dark crack pixels.
    Metrics:
    - ``contrast_ratio``: (bg - crack) contrast after op / before op.
      1.0 = unchanged, 0.0 = crack erased, >1 = crack more visible.
    - ``dark_pixel_retention``: fraction of crack pixels still among the
      darkest ``mask``-sized set after the op (rank-retention).
    """
    mask = crack_mask.astype(bool)
    if mask.sum() == 0:
        raise ValueError("empty crack mask")
    bg = ~mask

    def _contrast(arr: np.ndarray) -> float:
        crack_mean = float(arr[mask].mean())
        bg_mean = float(arr[bg].mean())
        return max(bg_mean - crack_mean, 0.0)

    before = _contrast(original.astype(np.float64))
    after = _contrast(processed.astype(np.float64))
    ratio = after / before if before > 1e-9 else 0.0

    k = int(mask.sum())
    before_dark = np.argsort(original.ravel())[:k]
    after_dark = np.argsort(processed.ravel())[:k]
    retention = float(np.intersect1d(before_dark, after_dark).size) / max(k, 1)
    return {
        "crack_contrast_before": round(before, 3),
        "crack_contrast_after": round(after, 3),
        "contrast_ratio": round(ratio, 4),
        "dark_pixel_retention": round(retention, 4),
    }
