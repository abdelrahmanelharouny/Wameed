"""Image Quality Assessment (IQS) — Stage 0/1 gate (SRS FR-004, master §8.3).

Metrics (all computed on the canonical grayscale array):
- ``saturation_ratio``     fraction of pixels >= ``saturation_threshold``
- ``underexposure_ratio``  fraction of pixels <= ``underexposure_threshold``
- ``blur_score``           variance of the Laplacian (higher = sharper)
- ``snr_proxy``            (p95 - p5) / robust noise (1.4826 * MAD of high-pass)
- ``ambient_contamination`` mean brightness of the outer border ring — in a
  dark-field EL capture the frame should be dark; a bright ring indicates
  ambient light leakage (proxy metric, calibrated per camera profile later)
- ``usable_roi_ratio``     fraction of pixels inside [low, high) window

Verdict (master §8.3): ``PASS`` | ``WARN`` | ``RETAKE`` | ``UNSUPPORTED_INPUT``.

HONESTY NOTE (master §8.3): the defaults in ``DEFAULT_THRESHOLDS`` are
engineering placeholders chosen to be visibly sane on the two authorized
corpora; they MUST be re-calibrated from a reference capture set of the actual
camera profile before production use (decision D-012). Every report records
``threshold_source`` so an auditor can see which values were used.

Phase 4.1 review (Workstream 3.4) — metric interpretations and their limits,
recorded so downstream users cannot over-read the numbers:

- ``saturation_ratio`` / ``underexposure_ratio``: evaluated on the canonical
  u8 conversion (``bit_depth_basis`` records this). For uint16 sources the
  conversion policy (D-015) decides where 65535 maps; saturation of the
  NATIVE signal is separately preserved as ``native_at_white_level_pixels``
  in the grayscale-conversion record — the two must not be conflated.
- ``blur_score_laplacian_var``: a focus proxy, NOT a sharpness ground truth;
  it is exposure- and texture-dependent (a genuinely sharp cell with faint
  metallization scores lower than a bright blurry one). Defensible as a
  RELATIVE gate per camera profile, not as an absolute cross-camera number.
- ``snr_proxy``: signal range over a robust high-pass noise estimate. LIMITS
  for EL: the Laplacian high-pass conflates sensor noise with real EL texture
  (grain, busbar edges), so the value UNDERESTIMATES SNR on textured cells;
  it is usable as a trend/gate metric per profile, not as a physical SNR in
  electrons. A calibrated alternative (flat-dark pairs, photon-transfer) needs
  camera calibration metadata (D-012/D-019) and is out of scope here.
- ``ambient_border_ring_mean``: a dark-field proxy — a bright outer ring is
  consistent with ambient leakage, but a module whose cells REACH the frame
  edge produces the same signal without any leakage. Reliable only when the
  capture framing guarantees a dark border (acquisition protocol, Phase 3
  doc) and after per-camera calibration; treated as WARN evidence only.
- Exposure thresholds across bit depths: thresholds are u8-scale by
  convention and applied to the canonical u8 conversion. Because that
  conversion is deterministic and image-INDEPENDENT (D-015), the thresholds
  behave consistently for any native bit depth; the native saturation truth
  stays in the conversion record.
- Camera-specific calibration metadata: NOT invented here. The gate ships
  placeholders (D-012) and every verdict carries ``threshold_source``; a
  camera profile (black/white levels, gain, exposure) becomes mandatory
  before production thresholds exist (see decision log D-019).
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

import cv2
import numpy as np

DEFAULT_THRESHOLDS: dict[str, Any] = {
    "saturation_threshold": 250,      # pixel value counted as saturated (u8 scale)
    "saturation_max_ratio": 0.02,     # RETAKE above this fraction
    "underexposure_threshold": 5,     # pixel value counted as black
    "underexposure_max_ratio": 0.60,  # RETAKE above this fraction (EL cells have big dark frames)
    "blur_min_score": 12.0,           # RETAKE below this Laplacian variance
    "blur_warn_score": 35.0,          # WARN below this
    "ambient_border_max_mean": 90.0,  # border-ring mean brightness (0-255)
    "usable_low": 8,
    "usable_high": 250,
    "border_ring_fraction": 0.04,     # outer ring width as fraction of min dim
}
THRESHOLD_SOURCE_PLACEHOLDER = "placeholder_defaults_v0 (re-calibrate from reference capture set)"

# Recorded interpretation basis for every verdict (Workstream 3.4 review).
BIT_DEPTH_BASIS = "u8_canonical_conversion (D-015 fixed-range; native saturation " \
                  "counts live in the grayscale_conversion record)"


@dataclass
class QualityReport:
    status: str                       # PASS | WARN | RETAKE | UNSUPPORTED_INPUT
    reasons: list[str] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)
    thresholds: dict[str, Any] = field(default_factory=dict)
    threshold_source: str = THRESHOLD_SOURCE_PLACEHOLDER
    duration_ms: float | None = None
    grid_detectability: str | None = None   # "not_assessed" for cell-level images
    bit_depth_basis: str = BIT_DEPTH_BASIS  # Phase 4.1: which representation the metrics read

    def to_dict(self) -> dict:
        return asdict(self)


def compute_quality_metrics(gray: np.ndarray, thresholds: dict[str, Any] | None = None) -> dict[str, float]:
    """Compute all §8.3 metrics on a grayscale uint8 array."""
    th = dict(DEFAULT_THRESHOLDS)
    th.update(thresholds or {})
    img = gray.astype(np.uint8)
    n = img.size
    if n == 0:
        raise ValueError("empty image")

    sat_ratio = float((img >= th["saturation_threshold"]).sum()) / n
    under_ratio = float((img <= th["underexposure_threshold"]).sum()) / n
    blur_score = float(cv2.Laplacian(img, cv2.CV_64F).var())
    snr_proxy = _snr_proxy(img)
    ring = _border_ring_mean(img, th["border_ring_fraction"])
    usable = float(((img >= th["usable_low"]) & (img < th["usable_high"])).sum()) / n

    return {
        "saturation_ratio": round(sat_ratio, 6),
        "underexposure_ratio": round(under_ratio, 6),
        "blur_score_laplacian_var": round(blur_score, 3),
        "snr_proxy": round(snr_proxy, 3),
        "ambient_border_ring_mean": round(ring, 2),
        "usable_roi_ratio": round(usable, 6),
    }


def _snr_proxy(img: np.ndarray) -> float:
    """(p95 - p5) / (1.4826 * MAD of the Laplacian high-pass) — exposure-invariant."""
    p5, p95 = np.percentile(img, [5, 95])
    signal = float(p95) - float(p5)
    hp = cv2.Laplacian(img, cv2.CV_64F)
    mad = np.median(np.abs(hp - np.median(hp))) * 1.4826
    noise = float(mad) if mad > 1e-6 else 1e-6
    return signal / noise


def _border_ring_mean(img: np.ndarray, fraction: float) -> float:
    h, w = img.shape[:2]
    k = max(1, int(round(fraction * min(h, w))))
    mask = np.zeros((h, w), dtype=bool)
    mask[:k, :] = True
    mask[-k:, :] = True
    mask[:, :k] = True
    mask[:, -k:] = True
    return float(img[mask].mean())


def assess_quality(
    gray: np.ndarray,
    thresholds: dict[str, Any] | None = None,
    threshold_source: str = THRESHOLD_SOURCE_PLACEHOLDER,
) -> QualityReport:
    """Full gate: metrics + verdict + reasons (FR-004)."""
    t0 = time.perf_counter()
    th = dict(DEFAULT_THRESHOLDS)
    th.update(thresholds or {})
    metrics = compute_quality_metrics(gray, th)
    reasons: list[str] = []
    status = "PASS"

    def fail_to(new_status: str, reason: str) -> None:
        nonlocal status
        reasons.append(reason)
        if new_status == "RETAKE" or (status == "PASS" and new_status == "WARN"):
            status = new_status

    if metrics["saturation_ratio"] > th["saturation_max_ratio"]:
        fail_to("RETAKE", f"saturation_ratio {metrics['saturation_ratio']:.4f} > {th['saturation_max_ratio']}")
    if metrics["underexposure_ratio"] > th["underexposure_max_ratio"]:
        fail_to("RETAKE", f"underexposure_ratio {metrics['underexposure_ratio']:.4f} > {th['underexposure_max_ratio']}")
    if metrics["blur_score_laplacian_var"] < th["blur_min_score"]:
        fail_to("RETAKE", f"blur score {metrics['blur_score_laplacian_var']:.2f} < {th['blur_min_score']} (image likely out of focus)")
    elif metrics["blur_score_laplacian_var"] < th["blur_warn_score"]:
        fail_to("WARN", f"blur score {metrics['blur_score_laplacian_var']:.2f} below warn threshold {th['blur_warn_score']}")
    if metrics["ambient_border_ring_mean"] > th["ambient_border_max_mean"]:
        fail_to("WARN", f"border-ring mean {metrics['ambient_border_ring_mean']:.1f} > {th['ambient_border_max_mean']} (possible ambient light)")

    report = QualityReport(
        status=status,
        reasons=reasons,
        metrics=metrics,
        thresholds={k: v for k, v in th.items()},
        threshold_source=threshold_source,
        duration_ms=round((time.perf_counter() - t0) * 1000, 3),
        grid_detectability="not_assessed",
    )
    return report
