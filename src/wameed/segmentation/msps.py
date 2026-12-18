"""Strict image/binary-mask pairing for the MSPS segmentation baseline."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


class MSPSMaskDataError(RuntimeError):
    """Raised when the local MSPS image/mask corpus is inconsistent."""


@dataclass(frozen=True)
class MSPSMaskPair:
    sample_id: str
    image_path: Path
    mask_path: Path
    image_sha256: str
    mask_sha256: str
    width: int
    height: int
    foreground_pixels: int

    @property
    def has_defect(self) -> bool:
        return self.foreground_pixels > 0

    def manifest_record(self) -> dict:
        return {
            "sample_id": self.sample_id,
            "image_sha256": self.image_sha256,
            "mask_sha256": self.mask_sha256,
            "width": self.width,
            "height": self.height,
            "foreground_pixels": self.foreground_pixels,
            "has_defect": self.has_defect,
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _index_images(root: str | Path, kind: str) -> dict[str, Path]:
    folder = Path(root).expanduser().resolve()
    if not folder.is_dir():
        raise MSPSMaskDataError(f"{kind} directory does not exist: {folder}")
    indexed: dict[str, Path] = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
            continue
        key = path.stem.casefold()
        if key in indexed:
            raise MSPSMaskDataError(
                f"ambiguous {kind} sample stem {path.stem!r}: {indexed[key]} and {path}"
            )
        indexed[key] = path
    if not indexed:
        raise MSPSMaskDataError(f"no supported {kind} images found under {folder}")
    return indexed


class MSPSMaskDataset:
    """Torch-compatible dataset yielding grayscale image and binary mask tensors."""

    def __init__(
        self,
        image_dir: str | Path,
        mask_dir: str | Path,
        *,
        image_size: int = 320,
    ) -> None:
        if image_size < 32:
            raise ValueError("image_size must be at least 32")
        images = _index_images(image_dir, "image")
        masks = _index_images(mask_dir, "mask")
        missing_masks = sorted(set(images) - set(masks))
        missing_images = sorted(set(masks) - set(images))
        if missing_masks or missing_images:
            raise MSPSMaskDataError(
                "image/mask stems must match exactly; "
                f"missing masks={missing_masks[:8]}, missing images={missing_images[:8]}"
            )

        pairs: list[MSPSMaskPair] = []
        for key in sorted(images):
            image_path, mask_path = images[key], masks[key]
            try:
                with Image.open(image_path) as image:
                    image.load()
                    width, height = image.size
                with Image.open(mask_path) as mask_image:
                    mask_image.load()
                    mask = np.asarray(mask_image.convert("L"), dtype=np.uint8)
            except Exception as exc:
                raise MSPSMaskDataError(f"failed to inspect paired sample {key}: {exc}") from exc
            if mask.shape != (height, width):
                raise MSPSMaskDataError(
                    f"image/mask dimensions differ for {key}: "
                    f"image={(width, height)}, mask={(mask.shape[1], mask.shape[0])}"
                )
            pairs.append(
                MSPSMaskPair(
                    sample_id=image_path.stem,
                    image_path=image_path,
                    mask_path=mask_path,
                    image_sha256=_sha256(image_path),
                    mask_sha256=_sha256(mask_path),
                    width=width,
                    height=height,
                    foreground_pixels=int(np.count_nonzero(mask)),
                )
            )
        self.pairs = pairs
        self.image_size = image_size

    def __len__(self) -> int:
        return len(self.pairs)

    def __getitem__(self, index: int):
        import torch

        pair = self.pairs[index]
        try:
            with Image.open(pair.image_path) as image:
                image = image.convert("L").resize(
                    (self.image_size, self.image_size), Image.Resampling.BILINEAR
                )
                image_array = np.asarray(image, dtype=np.float32) / 255.0
            with Image.open(pair.mask_path) as mask:
                mask = mask.convert("L").resize(
                    (self.image_size, self.image_size), Image.Resampling.NEAREST
                )
                mask_array = (np.asarray(mask, dtype=np.uint8) > 0).astype(np.float32)
        except Exception as exc:
            raise MSPSMaskDataError(
                f"failed to decode paired sample {pair.sample_id}: {exc}"
            ) from exc
        return (
            torch.from_numpy(image_array[None, :, :].copy()),
            torch.from_numpy(mask_array[None, :, :].copy()),
        )

    @property
    def manifest_records(self) -> list[dict]:
        return [pair.manifest_record() for pair in self.pairs]
