from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from wameed.segmentation.metrics import (
    binary_segmentation_metrics,
    select_validation_threshold,
)
from wameed.segmentation.msps import MSPSMaskDataError, MSPSMaskDataset


def test_binary_segmentation_metrics_perfect_prediction():
    targets = np.zeros((2, 16, 16), dtype=np.float32)
    targets[0, 2:7, 3:9] = 1.0
    targets[1, 5:12, 6:10] = 1.0
    metrics = binary_segmentation_metrics(targets, targets, threshold=0.5)
    assert metrics["dice"] == pytest.approx(1.0)
    assert metrics["iou"] == pytest.approx(1.0)
    assert metrics["macro_image_dice"] == pytest.approx(1.0)
    assert metrics["recall"] == pytest.approx(1.0)


def test_binary_segmentation_metrics_penalizes_false_positives():
    targets = np.zeros((1, 8, 8), dtype=np.float32)
    targets[0, 2:4, 2:4] = 1.0
    scores = targets.copy()
    scores[0, 0:2, 0:2] = 1.0
    metrics = binary_segmentation_metrics(scores, targets, threshold=0.5)
    assert metrics["dice"] == pytest.approx(0.5)
    assert metrics["precision"] == pytest.approx(0.5)
    assert metrics["recall"] == pytest.approx(1.0)


def test_validation_threshold_selection_is_validation_only():
    targets = np.zeros((2, 12, 12), dtype=np.float32)
    targets[:, 3:9, 3:9] = 1.0
    scores = targets * 0.8
    record = select_validation_threshold(scores, targets, candidates=(0.2, 0.5, 0.9))
    assert record["selected_threshold"] == 0.5
    assert record["selection_metric"] == "validation_macro_image_dice"
    assert record["test_used_for_selection"] is False


def test_msps_mask_dataset_pairs_images_and_masks(tmp_path):
    image_root = tmp_path / "images"
    mask_root = tmp_path / "masks"
    image_root.mkdir()
    mask_root.mkdir()
    Image.fromarray(np.full((20, 24), 120, dtype=np.uint8)).save(image_root / "Cell_01.png")
    mask = np.zeros((20, 24), dtype=np.uint8)
    mask[4:10, 7:15] = 255
    Image.fromarray(mask).save(mask_root / "cell_01.png")
    dataset = MSPSMaskDataset(image_root, mask_root, image_size=64)
    assert len(dataset) == 1
    assert dataset.pairs[0].has_defect
    assert dataset.pairs[0].foreground_pixels == 48
    assert len(dataset.manifest_records) == 1


def test_msps_mask_dataset_rejects_unmatched_stems(tmp_path):
    image_root = tmp_path / "images"
    mask_root = tmp_path / "masks"
    image_root.mkdir()
    mask_root.mkdir()
    Image.fromarray(np.zeros((16, 16), dtype=np.uint8)).save(image_root / "image.png")
    Image.fromarray(np.zeros((16, 16), dtype=np.uint8)).save(mask_root / "other.png")
    with pytest.raises(MSPSMaskDataError, match="stems must match"):
        MSPSMaskDataset(image_root, mask_root)


def test_unet_forward_and_loss_contract():
    torch = pytest.importorskip("torch")
    from wameed.segmentation.model import UNet, binary_segmentation_loss

    model = UNet(features=(8, 16, 32))
    images = torch.rand(2, 1, 65, 63)
    masks = torch.zeros(2, 1, 65, 63)
    masks[:, :, 15:35, 18:42] = 1.0
    logits = model(images)
    assert logits.shape == masks.shape
    loss = binary_segmentation_loss(logits, masks)
    assert torch.isfinite(loss)
    loss.backward()


def test_msps_mask_dataset_tensor_contract(tmp_path):
    torch = pytest.importorskip("torch")
    image_root = tmp_path / "images"
    mask_root = tmp_path / "masks"
    image_root.mkdir()
    mask_root.mkdir()
    Image.fromarray(np.full((20, 24), 127, dtype=np.uint8)).save(image_root / "a.png")
    mask = np.zeros((20, 24), dtype=np.uint8)
    mask[1:5, 2:9] = 255
    Image.fromarray(mask).save(mask_root / "a.png")
    image, target = MSPSMaskDataset(image_root, mask_root, image_size=64)[0]
    assert tuple(image.shape) == (1, 64, 64)
    assert tuple(target.shape) == (1, 64, 64)
    assert set(target.unique().tolist()).issubset({0.0, 1.0})
