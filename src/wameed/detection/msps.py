"""MSPS binary-mask adapter for a one-class object-detection baseline.

MSPS supplies binary semantic masks, not instance IDs or defect-type labels.
Connected components are converted to rectangular defect-region proposals.
This derived target contract is intentionally narrower than multi-class PVEL-AD.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


class MSPSDataError(RuntimeError):
    """Raised when the local MSPS image/mask corpus is inconsistent."""


@dataclass(frozen=True)
class MSPSPair:
    sample_id: str
    image_path: Path
    mask_path: Path
    image_sha256: str
    mask_sha256: str
    boxes: np.ndarray

    @property
    def has_defect(self) -> bool:
        return bool(len(self.boxes))

    def manifest_record(self) -> dict:
        return {
            "sample_id": self.sample_id,
            "image_sha256": self.image_sha256,
            "mask_sha256": self.mask_sha256,
            "derived_box_count": int(len(self.boxes)),
            "has_defect": self.has_defect,
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _index_images(root: str | Path, description: str) -> dict[str, Path]:
    folder = Path(root).resolve()
    if not folder.is_dir():
        raise MSPSDataError(f"{description} directory does not exist: {folder}")
    indexed: dict[str, Path] = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
            continue
        key = path.stem.casefold()
        if key in indexed:
            raise MSPSDataError(
                f"ambiguous {description} sample stem {path.stem!r}: "
                f"{indexed[key]} and {path}"
            )
        indexed[key] = path
    if not indexed:
        raise MSPSDataError(f"no supported {description} images found under {folder}")
    return indexed


def extract_component_boxes(mask: np.ndarray, min_component_area: int = 1) -> np.ndarray:
    """Convert a binary ground-truth mask to XYXY boxes for 8-connected regions.

    The returned boxes are derived annotations, not native instance boxes.
    A mask component is one detection target; adjacent defects may be merged
    and one physical defect may be split if the binary mask is disconnected.
    """
    if min_component_area < 1:
        raise ValueError("min_component_area must be at least 1")
    array = np.asarray(mask)
    if array.ndim == 3:
        binary = np.any(array > 0, axis=2).astype(np.uint8)
    elif array.ndim == 2:
        binary = (array > 0).astype(np.uint8)
    else:
        raise ValueError("mask must be a 2D or 3D array")
    if binary.size == 0:
        raise ValueError("mask must not be empty")
    if not binary.any():
        return np.zeros((0, 4), dtype=np.float32)

    count, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    boxes = []
    for component_id in range(1, count):
        x, y, width, height, area = (int(value) for value in stats[component_id])
        if area < min_component_area or width <= 0 or height <= 0:
            continue
        boxes.append((x, y, x + width, y + height))
    boxes.sort(key=lambda box: (box[1], box[0], box[3], box[2]))
    return np.asarray(boxes, dtype=np.float32).reshape(-1, 4)


class MSPSDetectionDataset:
    """Torch-compatible dataset over paired MSPS image and binary-mask folders.

    Pairing is by case-insensitive file stem. The dataset archive should be
    extracted without changing image or mask stems. No raw data is copied.
    """

    def __init__(
        self,
        image_dir: str | Path,
        mask_dir: str | Path,
        *,
        min_component_area: int = 1,
    ) -> None:
        if min_component_area < 1:
            raise ValueError("min_component_area must be at least 1")
        images = _index_images(image_dir, "image")
        masks = _index_images(mask_dir, "mask")
        missing_masks = sorted(set(images) - set(masks))
        missing_images = sorted(set(masks) - set(images))
        if missing_masks or missing_images:
            raise MSPSDataError(
                "image/mask stems must match exactly; "
                f"missing masks={missing_masks[:8]}, missing images={missing_images[:8]}"
            )

        pairs = []
        for key in sorted(images):
            image_path, mask_path = images[key], masks[key]
            try:
                with Image.open(mask_path) as mask_image:
                    mask = np.asarray(mask_image.convert("L"), dtype=np.uint8)
                with Image.open(image_path) as image:
                    image_size = image.size
            except Exception as exc:
                raise MSPSDataError(f"failed to inspect paired sample {key}: {exc}") from exc
            if mask.shape[::-1] != image_size:
                raise MSPSDataError(
                    f"image/mask dimensions differ for {key}: "
                    f"image={image_size}, mask={(mask.shape[1], mask.shape[0])}"
                )
            boxes = extract_component_boxes(mask, min_component_area)
            pairs.append(MSPSPair(
                sample_id=image_path.stem,
                image_path=image_path,
                mask_path=mask_path,
                image_sha256=_sha256(image_path),
                mask_sha256=_sha256(mask_path),
                boxes=boxes,
            ))
        self.pairs = pairs

    def __len__(self) -> int:
        return len(self.pairs)

    def __getitem__(self, index: int):
        import torch

        pair = self.pairs[index]
        try:
            with Image.open(pair.image_path) as image:
                gray = np.asarray(image.convert("L"), dtype=np.float32) / 255.0
        except Exception as exc:
            raise MSPSDataError(f"failed to decode image {pair.sample_id}: {exc}") from exc
        image_tensor = torch.from_numpy(np.repeat(gray[None, :, :], 3, axis=0).copy())
        boxes = torch.as_tensor(pair.boxes.copy(), dtype=torch.float32).reshape(-1, 4)
        labels = torch.ones((len(boxes),), dtype=torch.int64)
        target = {
            "boxes": boxes,
            "labels": labels,
            "image_id": torch.tensor(index, dtype=torch.int64),
            "area": (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]),
            "iscrowd": torch.zeros((len(boxes),), dtype=torch.int64),
        }
        return image_tensor, target

    @property
    def manifest_records(self) -> list[dict]:
        return [pair.manifest_record() for pair in self.pairs]
