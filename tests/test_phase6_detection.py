"""Synthetic contract tests for Phase 6 mask-derived defect-region detection."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from wameed.detection.metrics import evaluate_binary_detection
from wameed.detection.msps import MSPSDataError, MSPSDetectionDataset, extract_component_boxes
from wameed.detection.training import split_official_training_pool


def test_connected_components_become_deterministic_xyxy_boxes():
    mask = np.zeros((32, 40), dtype=np.uint8)
    mask[2:5, 3:8] = 255
    mask[20:24, 30:36] = 255
    boxes = extract_component_boxes(mask)
    assert boxes.tolist() == [[3.0, 2.0, 8.0, 5.0], [30.0, 20.0, 36.0, 24.0]]


def test_empty_and_filtered_masks_return_valid_empty_box_arrays():
    assert extract_component_boxes(np.zeros((8, 8), dtype=np.uint8)).shape == (0, 4)
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[2, 2] = 255
    assert extract_component_boxes(mask, min_component_area=2).shape == (0, 4)


def test_dataset_pairs_by_stem_and_validates_dimensions(tmp_path):
    images, masks = tmp_path / "images", tmp_path / "masks"
    images.mkdir()
    masks.mkdir()
    Image.fromarray(np.zeros((20, 30), dtype=np.uint8)).save(images / "cell_a.png")
    mask = np.zeros((20, 30), dtype=np.uint8)
    mask[3:7, 4:9] = 255
    Image.fromarray(mask).save(masks / "cell_a.png")
    dataset = MSPSDetectionDataset(images, masks)
    assert len(dataset) == 1
    assert dataset.pairs[0].sample_id == "cell_a"
    assert dataset.pairs[0].boxes.tolist() == [[4.0, 3.0, 9.0, 7.0]]


def test_dataset_rejects_unmatched_pairs(tmp_path):
    images, masks = tmp_path / "images", tmp_path / "masks"
    images.mkdir()
    masks.mkdir()
    Image.fromarray(np.zeros((20, 30), dtype=np.uint8)).save(images / "cell_a.png")
    Image.fromarray(np.zeros((20, 30), dtype=np.uint8)).save(masks / "cell_b.png")
    with pytest.raises(MSPSDataError, match="stems must match"):
        MSPSDetectionDataset(images, masks)


def test_detection_metrics_perfect_prediction_and_empty_prediction():
    targets = [np.asarray([[2, 3, 12, 13]], dtype=np.float32), np.zeros((0, 4), dtype=np.float32)]
    predictions = [
        {"boxes": np.asarray([[2, 3, 12, 13]], dtype=np.float32), "scores": np.asarray([0.99])},
        {"boxes": np.zeros((0, 4), dtype=np.float32), "scores": np.zeros((0,), dtype=np.float32)},
    ]
    result = evaluate_binary_detection(predictions, targets)
    assert result["AP50"] == pytest.approx(1.0)
    assert result["AP50_95"] == pytest.approx(1.0)
    assert result["precision_at_0.50"] == pytest.approx(1.0)
    assert result["recall_at_0.50"] == pytest.approx(1.0)
    assert result["f1_at_0.50"] == pytest.approx(1.0)


def test_detection_metrics_penalize_false_positive():
    targets = [np.asarray([[2, 3, 12, 13]], dtype=np.float32)]
    predictions = [{
        "boxes": np.asarray([[20, 20, 25, 25], [2, 3, 12, 13]], dtype=np.float32),
        "scores": np.asarray([0.99, 0.80]),
    }]
    result = evaluate_binary_detection(predictions, targets)
    assert result["AP50"] < 1.0
    assert result["precision_at_0.50"] == pytest.approx(0.5)


def test_faster_rcnn_factory_is_one_foreground_class():
    pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from wameed.detection.model import build_faster_rcnn

    model = build_faster_rcnn(min_size=64, max_size=128)
    assert model.roi_heads.box_predictor.cls_score.out_features == 2


def test_train_validation_split_supports_all_positive_mask_pool(tmp_path):
    images, masks = tmp_path / "images", tmp_path / "masks"
    images.mkdir()
    masks.mkdir()
    for index in range(4):
        Image.fromarray(np.zeros((20, 30), dtype=np.uint8)).save(images / f"cell_{index}.png")
        mask = np.zeros((20, 30), dtype=np.uint8)
        mask[3 + index:7 + index, 4:9] = 255
        Image.fromarray(mask).save(masks / f"cell_{index}.png")
    dataset = MSPSDetectionDataset(images, masks)
    train_ids, validation_ids = split_official_training_pool(
        dataset, seed=42, validation_fraction=0.25
    )
    assert len(train_ids) == 3
    assert len(validation_ids) == 1
    assert set(train_ids).isdisjoint(validation_ids)


def test_detection_prf_matches_best_unmatched_ground_truth():
    targets = [np.asarray([[0, 0, 10, 10], [2, 0, 12, 10]], dtype=np.float32)]
    predictions = [{
        "boxes": np.asarray([[0, 0, 10, 10], [0, 0, 10, 10]], dtype=np.float32),
        "scores": np.asarray([0.95, 0.80]),
    }]
    result = evaluate_binary_detection(predictions, targets, score_threshold=0.5)
    assert result["precision_at_0.50"] == pytest.approx(1.0)
    assert result["recall_at_0.50"] == pytest.approx(1.0)
    assert result["f1_at_0.50"] == pytest.approx(1.0)
