"""Classical feature extraction for the Phase 5 baseline (master §12.4 step prep).

Implements, without any model training:
- HOG (skimage) with recorded parameters
- LBP uniform-pattern histogram (skimage)
- gradient-magnitude statistics
- intensity histogram (16 bins)

Output: fixed-length vector + a record describing every parameter so a Phase 5
experiment can pin them (reproducibility, NFR-007). Feature vectors are stored
in reports ONLY as summary stats; raw vectors belong to the experiment store.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from skimage.feature import hog, local_binary_pattern


def extract_features(gray: np.ndarray,
                     hog_orientations: int = 9,
                     hog_pixels_per_cell: tuple[int, int] = (16, 16),
                     hog_cells_per_block: tuple[int, int] = (2, 2),
                     lbp_p: int = 8,
                     lbp_r: float = 1.0,
                     hist_bins: int = 16) -> dict[str, Any]:
    """Compute the classical feature set for one (grayscale) cell image."""
    img = gray.astype(np.float64) / 255.0
    img_u8 = gray.astype(np.uint8)

    hog_vec = hog(
        img,
        orientations=int(hog_orientations),
        pixels_per_cell=tuple(hog_pixels_per_cell),
        cells_per_block=tuple(hog_cells_per_block),
        block_norm="L2-Hys",
        feature_vector=True,
    )

    lbp = local_binary_pattern(img_u8, P=int(lbp_p), R=float(lbp_r), method="uniform")
    n_patterns = int(lbp_p) + 2
    lbp_hist, _ = np.histogram(lbp, bins=np.arange(0, n_patterns + 1), range=(0, n_patterns))
    lbp_hist = lbp_hist.astype(np.float64)
    lbp_hist /= max(lbp_hist.sum(), 1.0)

    gy, gx = np.gradient(img)
    magnitude = np.sqrt(gx * gx + gy * gy)

    hist, _ = np.histogram(img_u8, bins=int(hist_bins), range=(0, 256))
    hist = hist.astype(np.float64) / max(hist.sum(), 1.0)

    return {
        "vector": np.concatenate([hog_vec, lbp_hist, hist, [
            float(magnitude.mean()), float(magnitude.std()),
            float(img.mean()), float(img.std()),
        ]]).astype(np.float32),
        "record": {
            "hog": {
                "length": int(hog_vec.size),
                "orientations": int(hog_orientations),
                "pixels_per_cell": list(hog_pixels_per_cell),
                "cells_per_block": list(hog_cells_per_block),
                "block_norm": "L2-Hys",
            },
            "lbp": {"P": int(lbp_p), "R": float(lbp_r), "method": "uniform",
                    "hist_length": int(lbp_hist.size)},
            "intensity_hist": {"bins": int(hist_bins), "length": int(hist.size)},
            "gradient_stats": {"mean": round(float(magnitude.mean()), 5),
                               "std": round(float(magnitude.std()), 5)},
            "total_length": int(hog_vec.size + lbp_hist.size + hist.size + 4),
        },
    }
