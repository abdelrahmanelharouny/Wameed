"""Deterministic image fault injection for robustness and recovery testing."""
from __future__ import annotations

import numpy as np

AVAILABLE_IMAGE_FAULTS = (
    "brightness_drop",
    "gaussian_noise",
    "horizontal_occlusion",
    "central_occlusion",
    "saturation_clipping",
)


def inject_image_fault(
    image,
    fault: str,
    *,
    severity: float = 0.25,
    seed: int = 42,
) -> np.ndarray:
    """Return a fault-injected copy; the source image is never mutated."""
    source = np.asarray(image)
    if source.ndim not in (2, 3) or source.size == 0:
        raise ValueError("image must be a non-empty 2-D or 3-D array")
    if source.dtype not in (np.uint8, np.uint16):
        raise ValueError("fault injection supports uint8 and uint16 images only")
    if not np.isfinite(float(severity)) or not 0 < severity <= 1:
        raise ValueError("severity must be in (0,1]")
    if fault not in AVAILABLE_IMAGE_FAULTS:
        raise ValueError(f"unsupported image fault: {fault}")

    result = source.copy()
    rng = np.random.default_rng(seed)
    maximum = float(np.iinfo(source.dtype).max)
    if fault == "brightness_drop":
        result = np.clip(result.astype(np.float64) * (1.0 - severity), 0, maximum)
    elif fault == "gaussian_noise":
        noise = rng.normal(0.0, severity * maximum * 0.08, size=source.shape)
        result = np.clip(result.astype(np.float64) + noise, 0, maximum)
    elif fault == "horizontal_occlusion":
        rows = max(1, int(round(source.shape[0] * severity)))
        start = max(0, (source.shape[0] - rows) // 2)
        result[start:start + rows] = 0
    elif fault == "central_occlusion":
        height = max(1, int(round(source.shape[0] * severity)))
        width = max(1, int(round(source.shape[1] * severity)))
        y0 = (source.shape[0] - height) // 2
        x0 = (source.shape[1] - width) // 2
        result[y0:y0 + height, x0:x0 + width] = 0
    elif fault == "saturation_clipping":
        threshold = maximum * (1.0 - severity)
        result = np.where(result >= threshold, maximum, result)
    return result.astype(source.dtype, copy=False)
