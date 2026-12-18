"""Stage 0 — Image input & validation (master reference §12.1, SRS FR-001).

Rules implemented here:
- Strict open: corrupt/truncated files are reported, never guessed at.
- Bit depth preserved as far as the container allows; recorded, never silently
  down-converted.
- Orientation/dimensions/channel order verified and recorded.
- Metadata + image source type captured.
- The original image is immutable: every processing step returns NEW arrays.

Phase 4.1 (Workstream 3, decision D-015):
- Explicit intensity-conversion policy (:class:`IntensityPolicy`). uint16
  images are NO LONGER normalized by their observed maximum — that implicit,
  image-dependent scaling made different captures artificially comparable and
  destroyed absolute signal-level information. Conversions now use fixed,
  configurable black/white levels, are deterministic, and are fully recorded
  (scaling params, lossy flag, saturation/clipping counts).
- Explicit bit-depth semantics: ``bits_per_channel`` x ``n_channels`` =
  ``total_nominal_depth`` (legacy ``bit_depth`` keeps meaning "total nominal
  depth" for backward compatibility).
- Distinct purposes are never confused: native scientific measurement (dtype
  preserved), canonical algorithmic working representation (this policy),
  display normalization (out of scope for analysis paths).
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
MIN_BIT_DEPTH = 8

# PIL mode -> canonical channel order description
_MODE_CHANNELS = {
    "1": "1-gray", "L": "gray", "I;16": "gray-16", "I": "gray-32",
    "RGB": "RGB", "RGBA": "RGBA", "P": "palette",
}

# Full-scale white level per native dtype (fixed-range policy default)
_DTYPE_FULL_SCALE = {np.uint8: 255.0, np.uint16: 65535.0}


class ImageValidationError(ValueError):
    """Raised when an input is unsupported or structurally invalid (FR-001)."""


@dataclass
class IntensityPolicy:
    """Explicit, documented intensity-conversion contract (Phase 4.1, D-015).

    ``method="fixed_range_linear"`` maps ``[black_level, white_level]`` linearly
    onto ``[0, 255]`` and clips outside. Levels default to the NATIVE dtype
    full scale (0..255 for uint8, 0..65535 for uint16) — never to the observed
    image min/max, so two captures of the same scene with different signal
    levels convert DIFFERENTLY (comparability is preserved honestly instead of
    being manufactured by per-image normalization).

    For RGB(A) inputs the luminosity weights are applied first (in native
    scale), then the same fixed-range mapping. Alpha channels are dropped and
    the drop is recorded (``alpha_policy="ignore_recorded"``).
    """

    method: str = "fixed_range_linear"
    black_level: float | None = None       # None = native dtype minimum (0)
    white_level: float | None = None       # None = native dtype full scale
    rgb_weights: tuple[float, float, float] = (0.299, 0.587, 0.114)
    alpha_policy: str = "ignore_recorded"

    def resolve(self, native_dtype: np.dtype) -> tuple[float, float]:
        """Resolve (black, white) levels for a native dtype; validates range."""
        full = _DTYPE_FULL_SCALE.get(np.dtype(native_dtype).type)
        if full is None:
            raise ImageValidationError(
                f"dtype {native_dtype} has no defined full-scale level; provide "
                "explicit black_level/white_level in IntensityPolicy"
            )
        black = float(self.black_level) if self.black_level is not None else 0.0
        white = float(self.white_level) if self.white_level is not None else full
        if not (0.0 <= black < white <= full):
            raise ImageValidationError(
                f"invalid intensity window [black={black}, white={white}] for "
                f"dtype {native_dtype} (require 0 <= black < white <= {full})"
            )
        return black, white

    def to_dict(self) -> dict:
        return {
            "method": self.method,
            "black_level": self.black_level,
            "white_level": self.white_level,
            "rgb_weights": list(self.rgb_weights),
            "alpha_policy": self.alpha_policy,
        }


DEFAULT_INTENSITY_POLICY = IntensityPolicy()


@dataclass
class ImageProvenance:
    """Who/where/what for one input image (traceability, NFR-002).

    Bit-depth semantics (Phase 4.1, Workstream 3.3):
    - ``bits_per_channel``: native bits per channel (8 or 16).
    - ``n_channels``: number of channels (1 for grayscale).
    - ``total_nominal_depth``: ``bits_per_channel * n_channels``.
    - legacy ``bit_depth`` keeps its historical meaning = total nominal depth.
    """

    image_id: str
    source_type: str              # "file" | "camera" | "array"
    native_path: str | None
    sha256: str | None
    width: int
    height: int
    native_mode: str              # PIL mode as read
    bit_depth: int                # legacy: total nominal pixel depth
    channel_order: str
    native_dtype: str = ""        # numpy dtype name of the native array
    bits_per_channel: int = 0
    n_channels: int = 1
    total_nominal_depth: int = 0
    native_range: tuple[int, int] = (0, 255)
    format: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "image_id": self.image_id,
            "source_type": self.source_type,
            "native_path": self.native_path,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "native_mode": self.native_mode,
            "bit_depth": self.bit_depth,
            "channel_order": self.channel_order,
            "native_dtype": self.native_dtype,
            "bits_per_channel": self.bits_per_channel,
            "n_channels": self.n_channels,
            "total_nominal_depth": self.total_nominal_depth,
            "native_range": [int(self.native_range[0]), int(self.native_range[1])],
            "format": self.format,
            "extra": dict(self.extra),
        }


@dataclass
class ValidatedImage:
    """Immutable original + provenance. All downstream stages read, never write."""

    image: np.ndarray             # canonical ndarray (H, W) or (H, W, C), uint8/uint16
    provenance: ImageProvenance


def sha256_file(path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def _mode_bit_depth(mode: str) -> int:
    return {"1": 1, "L": 8, "I;16": 16, "I": 32, "RGB": 24, "RGBA": 32, "P": 8}.get(mode, 8)


def _depth_semantics(arr: np.ndarray) -> dict:
    """Explicit per-channel/total depth decomposition for a native array."""
    dtype = np.dtype(arr.dtype)
    n_channels = int(arr.shape[2]) if arr.ndim == 3 else 1
    if dtype == np.uint16:
        bits_per_channel = 16
        native_range = (0, 65535)
    elif dtype == np.uint8:
        bits_per_channel = 8
        native_range = (0, 255)
    elif dtype == np.int32:
        bits_per_channel = 32
        native_range = (-2**31, 2**31 - 1)
    else:  # defensive; validate_array rejects these before analysis
        bits_per_channel = int(dtype.itemsize * 8)
        info = np.iinfo(dtype) if dtype.kind in "iu" else None
        native_range = (int(info.min), int(info.max)) if info is not None else (0, 255)
    return {
        "native_dtype": dtype.name,
        "bits_per_channel": bits_per_channel,
        "n_channels": n_channels,
        "total_nominal_depth": bits_per_channel * n_channels,
        "native_range": native_range,
    }


def load_image(path: Path | str, image_id: str | None = None) -> ValidatedImage:
    """Stage 0 entry: strict file load + validation (master §12.1)."""
    t0 = time.perf_counter()
    path = Path(path)
    if not path.exists():
        raise ImageValidationError(f"file not found: {path}")
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ImageValidationError(
            f"unsupported file type '{path.suffix}' (supported: {sorted(SUPPORTED_SUFFIXES)})"
        )
    try:
        with Image.open(path) as img:
            img.load()
            pil_mode = img.mode
            pil_format = img.format
            if pil_mode == "P":
                # Palette indices are not grayscale intensities. Decode the
                # palette before handing pixels to the analysis pipeline.
                decoded_mode = "RGBA" if "transparency" in img.info else "RGB"
                arr = np.asarray(img.convert(decoded_mode)).copy()
            else:
                decoded_mode = pil_mode
                arr = np.asarray(img).copy()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError(f"corrupt or unreadable image {path.name}: {exc}") from exc

    if arr.ndim not in (2, 3):
        raise ImageValidationError(f"unexpected array rank {arr.ndim} for {path.name}")
    height, width = arr.shape[:2]
    if height < 8 or width < 8:
        raise ImageValidationError(f"image too small ({width}x{height}) for analysis: {path.name}")

    source_bit_depth = _mode_bit_depth(pil_mode)
    if source_bit_depth < MIN_BIT_DEPTH:
        raise ImageValidationError(
            f"unsupported bit depth {source_bit_depth} (<{MIN_BIT_DEPTH}) in {path.name}"
        )
    sem = _depth_semantics(arr)
    # Keep the legacy bit_depth field aligned with the decoded analysis array
    # (bits_per_channel * n_channels). Preserve the file's encoded depth
    # separately because palette images may expand from 8-bit indices to RGB(A).
    bit_depth = sem["total_nominal_depth"]
    prov = ImageProvenance(
        image_id=image_id or path.stem,
        source_type="file",
        native_path=str(path),
        sha256=sha256_file(path),
        width=int(width),
        height=int(height),
        native_mode=pil_mode,
        bit_depth=bit_depth,
        channel_order=(
            f"{decoded_mode} (palette decoded)"
            if pil_mode == "P"
            else _MODE_CHANNELS.get(pil_mode, pil_mode)
        ),
        native_dtype=sem["native_dtype"],
        bits_per_channel=sem["bits_per_channel"],
        n_channels=sem["n_channels"],
        total_nominal_depth=sem["total_nominal_depth"],
        native_range=sem["native_range"],
        format=pil_format,
        extra={
            "load_ms": round((time.perf_counter() - t0) * 1000, 3),
            "source_bit_depth": source_bit_depth,
            **({"palette_decoded": True, "decoded_mode": decoded_mode}
               if pil_mode == "P" else {}),
        },
    )
    return ValidatedImage(image=arr, provenance=prov)


def validate_array(arr: np.ndarray, image_id: str, source_type: str = "array") -> ValidatedImage:
    """Validate an in-memory frame (camera/mock path) through the same rules."""
    if arr.ndim not in (2, 3):
        raise ImageValidationError(f"unexpected array rank {arr.ndim}")
    if arr.ndim == 3 and arr.shape[2] not in (3, 4):
        raise ImageValidationError(
            f"unsupported channel count {arr.shape[2]} (expected RGB=3 or RGBA=4)"
        )
    if arr.dtype not in (np.uint8, np.uint16):
        raise ImageValidationError(f"unsupported dtype {arr.dtype} (use uint8/uint16)")
    height, width = arr.shape[:2]
    if height < 8 or width < 8:
        raise ImageValidationError(f"image too small ({width}x{height})")
    mode = "L" if arr.ndim == 2 else ("RGB" if arr.shape[2] == 3 else "RGBA")
    sem = _depth_semantics(arr)
    prov = ImageProvenance(
        image_id=image_id,
        source_type=source_type,
        native_path=None,
        sha256=None,
        width=int(width),
        height=int(height),
        native_mode=mode,
        bit_depth=sem["total_nominal_depth"],   # legacy: total nominal depth
        channel_order=_MODE_CHANNELS.get(mode, mode),
        native_dtype=sem["native_dtype"],
        bits_per_channel=sem["bits_per_channel"],
        n_channels=sem["n_channels"],
        total_nominal_depth=sem["total_nominal_depth"],
        native_range=sem["native_range"],
    )
    return ValidatedImage(image=arr.copy(), provenance=prov)


# ---------------------------------------------------------------------
# Intensity conversion (Phase 4.1, D-015): explicit, deterministic, recorded
# ---------------------------------------------------------------------

def convert_to_grayscale(image: np.ndarray,
                         policy: IntensityPolicy | None = None) -> tuple[np.ndarray, dict]:
    """Canonical grayscale conversion under an explicit, recorded policy.

    Returns ``(gray_u8, record)``. The record documents every scaling decision
    so an auditor can reconstruct the conversion bit-exactly:
    native dtype, method, black/white levels, scale/offset, whether the
    conversion was lossy, how many native pixels were clipped at the
    black/white window edges (saturation information is PRESERVED as counts —
    never silently discarded), and whether an alpha channel was dropped.

    Raises :class:`ImageValidationError` for unsupported layouts (including
    32-bit signed "I"-mode arrays, which historically wrapped silently through
    ``astype(np.uint8)`` — that silent overflow is now an explicit error).
    """
    pol = policy or DEFAULT_INTENSITY_POLICY
    if pol.method != "fixed_range_linear":
        raise ImageValidationError(f"unknown intensity policy method '{pol.method}'")
    img = np.asarray(image)
    if img.ndim not in (2, 3):
        raise ImageValidationError(f"cannot convert rank-{img.ndim} array to grayscale")
    record: dict = {
        "policy": pol.to_dict(),
        "native_dtype": img.dtype.name,
        "output_dtype": "uint8",
        "shape": [int(d) for d in img.shape],
        "lossy": False,
        "alpha_dropped": False,
        "clipped_low_pixels": 0,
        "clipped_high_pixels": 0,
        "native_at_white_level_pixels": 0,
        "notes": [],
    }

    def _fixed_range(values: np.ndarray, black: float, white: float) -> np.ndarray:
        scale = 255.0 / (white - black)
        scaled = (values.astype(np.float64) - black) * scale
        clipped_low = int((values < black).sum())
        clipped_high = int((values > white).sum())
        record["clipped_low_pixels"] = clipped_low
        record["clipped_high_pixels"] = clipped_high
        record["native_at_white_level_pixels"] = int((values >= white).sum())
        record["scale"] = round(scale, 10)
        record["offset"] = round(-black * scale, 10)
        if clipped_low or clipped_high:
            record["notes"].append(
                f"{clipped_low + clipped_high} native pixels outside the "
                f"[{black}, {white}] window were clipped (recorded, not silently discarded)")
        return np.clip(np.rint(scaled), 0, 255).astype(np.uint8)

    if img.ndim == 2:
        dtype = img.dtype
        if dtype == np.uint8:
            black, white = pol.resolve(dtype)
            if black == 0.0 and white == 255.0:
                record["notes"].append("uint8 passthrough (no rescaling)")
                record["native_at_white_level_pixels"] = int((img >= 255).sum())
                return img.astype(np.uint8).copy(), record
            return _fixed_range(img, black, white), record
        if dtype == np.uint16:
            black, white = pol.resolve(dtype)
            out = _fixed_range(img, black, white)
            record["lossy"] = True
            record["notes"].append(
                f"uint16 -> uint8 fixed-range linear [{black}, {white}]; "
                "observed-max normalization deliberately NOT used (D-015)")
            return out, record
        raise ImageValidationError(
            f"unsupported grayscale dtype {dtype} for conversion; supported: uint8, uint16 "
            "(other native layouts must stay native and define an explicit policy)")

    n_channels = int(img.shape[2])
    if n_channels not in (3, 4):
        raise ImageValidationError(
            f"cannot convert {n_channels}-channel image to grayscale (supported: 3=RGB, 4=RGBA)")
    dtype = img.dtype
    if dtype not in (np.uint8, np.uint16):
        raise ImageValidationError(
            f"unsupported multichannel dtype {dtype} for conversion; supported: uint8, uint16")
    black, white = pol.resolve(dtype)
    weights = np.asarray(pol.rgb_weights, dtype=np.float64)
    rgb = img[:, :, :3].astype(np.float64)
    luminance = rgb[:, :, 0] * weights[0] + rgb[:, :, 1] * weights[1] + rgb[:, :, 2] * weights[2]
    if n_channels == 4:
        record["alpha_dropped"] = True
        record["notes"].append(
            f"alpha channel dropped by policy '{pol.alpha_policy}' (recorded)")
    out = _fixed_range(luminance, black, white)
    if dtype == np.uint16:
        record["lossy"] = True
        record["notes"].append(
            f"uint16 {n_channels}-channel -> uint8 luminosity + fixed-range [{black}, {white}]")
    return out, record


def to_grayscale_u8(image: np.ndarray, policy: IntensityPolicy | None = None) -> np.ndarray:
    """Backward-compatible wrapper returning only the converted array.

    Default policy = D-015 fixed-range linear with native full-scale levels:
    deterministic and image-INDEPENDENT. (Historically uint16 was normalized
    by its observed maximum — that behavior is retired; see convert_to_grayscale.)
    """
    gray, _ = convert_to_grayscale(image, policy)
    return gray
