"""Classical feature extraction for the Phase 5 baseline (master §12.4 step prep).

Implements, without any model training:
- HOG (skimage) with recorded parameters
- LBP uniform-pattern histogram (skimage)
- gradient-magnitude statistics
- intensity histogram (16 bins)

Output: fixed-length vector + a record describing every parameter so a Phase 5
experiment can pin them (reproducibility, NFR-007). Feature vectors are stored
in reports ONLY as summary stats; raw vectors belong to the experiment store.

Phase 4.1 (Workstream 1.2, decision D-014): ONE shared configuration contract.
``resolve_feature_params`` is the single merge/validation point used by BOTH
the cell-level ``features`` stage and the full-module per-cell
``cell_features`` stage — no hidden different defaults, and the parameters
actually used are recorded next to every result. For a compatible
(image_shape, config) pair the feature dimension is deterministic; an
incompatible pair raises :class:`FeatureConfigError` BEFORE any expensive
computation, with an actionable message.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from skimage.feature import hog, local_binary_pattern

# ---------------------------------------------------------------- contract
DEFAULT_FEATURE_PARAMS: dict[str, Any] = {
    "hog_orientations": 9,
    "hog_pixels_per_cell": (16, 16),
    "hog_cells_per_block": (2, 2),
    "lbp_p": 8,
    "lbp_r": 1.0,
    "hist_bins": 16,
}

_FEATURE_PARAM_KEYS = tuple(DEFAULT_FEATURE_PARAMS.keys())


class FeatureConfigError(ValueError):
    """Raised when a feature configuration is invalid or image-incompatible."""


def resolve_feature_params(params: dict | None = None) -> dict[str, Any]:
    """Single shared merge/validation point for feature configuration.

    Merges user params over :data:`DEFAULT_FEATURE_PARAMS` (no hidden defaults
    anywhere else), validates types/ranges, and returns a plain dict with the
    SAME keys every time. Raises :class:`FeatureConfigError` on invalid values.
    """
    merged = {k: v for k, v in DEFAULT_FEATURE_PARAMS.items()}
    for key, value in (params or {}).items():
        if key not in _FEATURE_PARAM_KEYS:
            raise FeatureConfigError(
                f"unknown feature parameter '{key}' (valid: {sorted(_FEATURE_PARAM_KEYS)})")
        merged[key] = value

    hog_orientations = merged["hog_orientations"]
    if not isinstance(hog_orientations, (int, np.integer)) or hog_orientations < 1:
        raise FeatureConfigError(f"hog_orientations must be a positive int, got {hog_orientations!r}")
    ppc = tuple(merged["hog_pixels_per_cell"])
    if len(ppc) != 2 or not all(isinstance(v, (int, np.integer)) and v > 0 for v in ppc):
        raise FeatureConfigError(
            f"hog_pixels_per_cell must be two positive ints, got {ppc!r}")
    cpb = tuple(merged["hog_cells_per_block"])
    if len(cpb) != 2 or not all(isinstance(v, (int, np.integer)) and v > 0 for v in cpb):
        raise FeatureConfigError(f"hog_cells_per_block must be two positive ints, got {cpb!r}")
    lbp_p = merged["lbp_p"]
    if not isinstance(lbp_p, (int, np.integer)) or lbp_p < 1 or lbp_p > 32:
        raise FeatureConfigError(f"lbp_p must be an int in [1, 32], got {lbp_p!r}")
    lbp_r = merged["lbp_r"]
    if not isinstance(lbp_r, (int, float, np.floating)) or lbp_r <= 0:
        raise FeatureConfigError(f"lbp_r must be a positive number, got {lbp_r!r}")
    hist_bins = merged["hist_bins"]
    if not isinstance(hist_bins, (int, np.integer)) or not 2 <= hist_bins <= 256:
        raise FeatureConfigError(f"hist_bins must be an int in [2, 256], got {hist_bins!r}")

    return {
        "hog_orientations": int(hog_orientations),
        "hog_pixels_per_cell": (int(ppc[0]), int(ppc[1])),
        "hog_cells_per_block": (int(cpb[0]), int(cpb[1])),
        "lbp_p": int(lbp_p),
        "lbp_r": float(lbp_r),
        "hist_bins": int(hist_bins),
    }


def validate_feature_compatibility(params: dict[str, Any], image_shape: tuple[int, ...]) -> None:
    """Raise :class:`FeatureConfigError` when the config cannot apply to a shape.

    Guarantees the deterministic-dimension contract: when this passes, HOG/LBP
    produce a fixed vector length for that (shape, config) pair.
    """
    h, w = int(image_shape[0]), int(image_shape[1])
    pw, ph = params["hog_pixels_per_cell"]  # skimage convention: [0]=columns, [1]=rows
    n_cells_x = w // pw
    n_cells_y = h // ph
    if n_cells_x < 1 or n_cells_y < 1:
        raise FeatureConfigError(
            f"image {w}x{h} smaller than hog_pixels_per_cell ({pw}, {ph}): "
            "HOG cannot produce a feature vector for this shape/config pair")
    cpb_x, cpb_y = params["hog_cells_per_block"]
    if cpb_x > n_cells_x or cpb_y > n_cells_y:
        raise FeatureConfigError(
            f"hog_cells_per_block {params['hog_cells_per_block']} exceeds the "
            f"{n_cells_y}x{n_cells_x} cell grid of a {w}x{h} image with "
            f"pixels_per_cell {params['hog_pixels_per_cell']}")


def expected_feature_length(shape: tuple[int, int], params: dict[str, Any]) -> int:
    """Deterministic feature-vector length for a (shape, config) pair.

    HOG block layout: blocks = (n_cells - cells_per_block + 1) per axis (at
    least one block); length = blocks_x * blocks_y * cpb_x * cpb_y * orientations.
    Plus LBP histogram (P+2), intensity histogram (bins) and 4 scalars.
    """
    h, w = int(shape[0]), int(shape[1])
    pw, ph = params["hog_pixels_per_cell"]  # [0]=columns (x), [1]=rows (y)
    cpb_x, cpb_y = params["hog_cells_per_block"]
    n_cells_x = w // pw
    n_cells_y = h // ph
    blocks_x = max(n_cells_x - cpb_x + 1, 1)
    blocks_y = max(n_cells_y - cpb_y + 1, 1)
    hog_len = blocks_x * blocks_y * cpb_x * cpb_y * params["hog_orientations"]
    return int(hog_len + params["lbp_p"] + 2 + params["hist_bins"] + 4)


def extract_features(gray: np.ndarray,
                     hog_orientations: int = 9,
                     hog_pixels_per_cell: tuple[int, int] = (16, 16),
                     hog_cells_per_block: tuple[int, int] = (2, 2),
                     lbp_p: int = 8,
                     lbp_r: float = 1.0,
                     hist_bins: int = 16) -> dict[str, Any]:
    """Compute the classical feature set for one (grayscale) cell image.

    Validates the (shape, config) pair first and raises
    :class:`FeatureConfigError` with an actionable message instead of leaking
    a cryptic internal error. The record pins every parameter actually used.
    """
    params = resolve_feature_params({
        "hog_orientations": hog_orientations,
        "hog_pixels_per_cell": tuple(hog_pixels_per_cell),
        "hog_cells_per_block": tuple(hog_cells_per_block),
        "lbp_p": lbp_p,
        "lbp_r": lbp_r,
        "hist_bins": hist_bins,
    })
    img_u8 = np.ascontiguousarray(gray.astype(np.uint8))
    validate_feature_compatibility(params, img_u8.shape)
    img = img_u8.astype(np.float64) / 255.0

    hog_vec = hog(
        img,
        orientations=params["hog_orientations"],
        pixels_per_cell=params["hog_pixels_per_cell"],
        cells_per_block=params["hog_cells_per_block"],
        block_norm="L2-Hys",
        feature_vector=True,
    )

    lbp = local_binary_pattern(img_u8, P=params["lbp_p"], R=params["lbp_r"], method="uniform")
    n_patterns = params["lbp_p"] + 2
    lbp_hist, _ = np.histogram(lbp, bins=np.arange(0, n_patterns + 1), range=(0, n_patterns))
    lbp_hist = lbp_hist.astype(np.float64)
    lbp_hist /= max(lbp_hist.sum(), 1.0)

    gy, gx = np.gradient(img)
    magnitude = np.sqrt(gx * gx + gy * gy)

    hist, _ = np.histogram(img_u8, bins=params["hist_bins"], range=(0, 256))
    hist = hist.astype(np.float64) / max(hist.sum(), 1.0)

    return {
        "vector": np.concatenate([hog_vec, lbp_hist, hist, [
            float(magnitude.mean()), float(magnitude.std()),
            float(img.mean()), float(img.std()),
        ]]).astype(np.float32),
        "record": {
            "hog": {
                "length": int(hog_vec.size),
                "orientations": params["hog_orientations"],
                "pixels_per_cell": list(params["hog_pixels_per_cell"]),
                "cells_per_block": list(params["hog_cells_per_block"]),
                "block_norm": "L2-Hys",
            },
            "lbp": {"P": params["lbp_p"], "R": params["lbp_r"], "method": "uniform",
                    "hist_length": int(lbp_hist.size)},
            "intensity_hist": {"bins": params["hist_bins"], "length": int(hist.size)},
            "gradient_stats": {"mean": round(float(magnitude.mean()), 5),
                               "std": round(float(magnitude.std()), 5)},
            "expected_length": expected_feature_length(img_u8.shape, params),
            "total_length": int(hog_vec.size + lbp_hist.size + hist.size + 4),
        },
    }
