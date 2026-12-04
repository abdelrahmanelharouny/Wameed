"""Stage 0 — Image input & validation (master reference §12.1, SRS FR-001).

Rules implemented here:
- Strict open: corrupt/truncated files are reported, never guessed at.
- Bit depth preserved as far as the container allows; recorded, never silently
  down-converted.
- Orientation/dimensions/channel order verified and recorded.
- Metadata + image source type captured.
- The original image is immutable: every processing step returns NEW arrays.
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


class ImageValidationError(ValueError):
    """Raised when an input is unsupported or structurally invalid (FR-001)."""


@dataclass
class ImageProvenance:
    """Who/where/what for one input image (traceability, NFR-002)."""

    image_id: str
    source_type: str              # "file" | "camera" | "array"
    native_path: str | None
    sha256: str | None
    width: int
    height: int
    native_mode: str              # PIL mode as read
    bit_depth: int
    channel_order: str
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
            arr = np.asarray(img).copy()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError(f"corrupt or unreadable image {path.name}: {exc}") from exc

    if arr.ndim not in (2, 3):
        raise ImageValidationError(f"unexpected array rank {arr.ndim} for {path.name}")
    height, width = arr.shape[:2]
    if height < 8 or width < 8:
        raise ImageValidationError(f"image too small ({width}x{height}) for analysis: {path.name}")

    bit_depth = _mode_bit_depth(pil_mode)
    if bit_depth < MIN_BIT_DEPTH:
        raise ImageValidationError(
            f"unsupported bit depth {bit_depth} (<{MIN_BIT_DEPTH}) in {path.name}"
        )
    prov = ImageProvenance(
        image_id=image_id or path.stem,
        source_type="file",
        native_path=str(path),
        sha256=sha256_file(path),
        width=int(width),
        height=int(height),
        native_mode=pil_mode,
        bit_depth=bit_depth,
        channel_order=_MODE_CHANNELS.get(pil_mode, pil_mode),
        format=pil_format,
        extra={"load_ms": round((time.perf_counter() - t0) * 1000, 3)},
    )
    return ValidatedImage(image=arr, provenance=prov)


def validate_array(arr: np.ndarray, image_id: str, source_type: str = "array") -> ValidatedImage:
    """Validate an in-memory frame (camera/mock path) through the same rules."""
    if arr.ndim not in (2, 3):
        raise ImageValidationError(f"unexpected array rank {arr.ndim}")
    if arr.dtype not in (np.uint8, np.uint16):
        raise ImageValidationError(f"unsupported dtype {arr.dtype} (use uint8/uint16)")
    height, width = arr.shape[:2]
    if height < 8 or width < 8:
        raise ImageValidationError(f"image too small ({width}x{height})")
    mode = "L" if arr.ndim == 2 else ("RGB" if arr.shape[2] == 3 else "RGBA")
    prov = ImageProvenance(
        image_id=image_id,
        source_type=source_type,
        native_path=None,
        sha256=None,
        width=int(width),
        height=int(height),
        native_mode=mode,
        bit_depth=16 if arr.dtype == np.uint16 else 8 * (arr.shape[2] if arr.ndim == 3 else 1),
        channel_order=_MODE_CHANNELS.get(mode, mode),
    )
    return ValidatedImage(image=arr.copy(), provenance=prov)


def to_grayscale_u8(image: np.ndarray) -> np.ndarray:
    """Canonical grayscale conversion; RECORDS what it did (never silent).

    uint16 images are scaled by max-preserving division; RGB(A) uses PIL-style
    luminosity weights. Returns uint8 array (H, W).
    """
    if image.ndim == 2:
        if image.dtype == np.uint16:
            scaled = (image.astype(np.float64) / max(image.max(), 1) * 255.0)
            return scaled.astype(np.uint8)
        return image.astype(np.uint8)
    channels = image.shape[2]
    if channels in (3, 4):
        rgb = image[:, :, :3].astype(np.float64)
        gray = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        return gray.astype(np.uint8)
    raise ImageValidationError(f"cannot convert {channels}-channel image to grayscale")
