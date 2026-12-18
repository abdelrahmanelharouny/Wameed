from __future__ import annotations

import json

import numpy as np
import pytest
from PIL import Image

from wameed.detection.coco import (
    COCOAnnotationError,
    COCOBBoxDataset,
    evaluate_multiclass_detection,
    split_by_specimen_group,
)


def _make_coco(tmp_path, name, groups):
    root = tmp_path / name
    root.mkdir()
    images = []
    annotations = []
    for index, group in enumerate(groups):
        Image.fromarray(np.zeros((128, 128, 3), dtype=np.uint8)).save(root / f"{index}.png")
        images.append({
            "id": index + 1, "file_name": f"{index}.png",
            "width": 128, "height": 128, "specimen_group": group,
        })
        for category_id in range(1, 5):
            annotations.append({
                "id": (index * 4) + category_id,
                "image_id": index + 1,
                "category_id": category_id,
                "bbox": [10 + category_id * 2, 10, 8, 8],
                "area": 64,
                "iscrowd": 0,
            })
    payload = {
        "images": images,
        "annotations": annotations,
        "categories": [
            {"id": 1, "name": "micro_crack"},
            {"id": 2, "name": "finger_interruption"},
            {"id": 3, "name": "busbar_defect"},
            {"id": 4, "name": "dark_inactive_region"},
        ],
    }
    annotation_file = tmp_path / f"{name}.json"
    annotation_file.write_text(json.dumps(payload), encoding="utf-8")
    return root, annotation_file


def test_coco_dataset_loads_reviewed_classes_and_group_metadata(tmp_path):
    root, annotations = _make_coco(tmp_path, "train", ["cell-a", "cell-b", "cell-c"])
    dataset = COCOBBoxDataset(root, annotations)
    assert len(dataset) == 3
    assert dataset.class_names == (
        "micro_crack", "finger_interruption", "busbar_defect", "dark_inactive_region"
    )
    assert dataset.category_counts["micro_crack"] == 3
    train, val, train_groups, val_groups = split_by_specimen_group(dataset, seed=2)
    assert set(train_groups).isdisjoint(val_groups)
    assert len(train) + len(val) == len(dataset)


def test_coco_dataset_rejects_path_traversal(tmp_path):
    root, annotations = _make_coco(tmp_path, "train", ["cell-a", "cell-b", "cell-c"])
    payload = json.loads(annotations.read_text())
    payload["images"][0]["file_name"] = "../escape.png"
    annotations.write_text(json.dumps(payload))
    with pytest.raises(COCOAnnotationError, match="escapes image_root"):
        COCOBBoxDataset(root, annotations)


def test_coco_split_requires_multiple_specimen_groups(tmp_path):
    root, annotations = _make_coco(tmp_path, "train", ["same", "same", "same"])
    dataset = COCOBBoxDataset(root, annotations)
    with pytest.raises(COCOAnnotationError, match="at least three distinct"):
        split_by_specimen_group(dataset)


def test_multiclass_metrics_report_per_class_and_small_object_recall():
    targets = [{
        "boxes": np.asarray([[10, 10, 18, 18], [50, 50, 110, 110]], dtype=np.float32),
        "labels": np.asarray([1, 3], dtype=np.int64),
    }]
    predictions = [{
        "boxes": np.asarray([[10, 10, 18, 18], [50, 50, 110, 110]], dtype=np.float32),
        "scores": np.asarray([0.99, 0.98], dtype=np.float32),
        "labels": np.asarray([1, 3], dtype=np.int64),
    }]
    result = evaluate_multiclass_detection(
        predictions, targets,
        ("micro_crack", "finger_interruption", "busbar_defect", "dark_inactive_region"),
    )
    assert result["per_class"]["micro_crack"]["AP50"] == pytest.approx(1.0)
    assert result["per_class"]["finger_interruption"]["AP50"] is None
    assert result["recall_by_ground_truth_box_area"]["small"]["recall"] == pytest.approx(1.0)
    assert result["recall_by_ground_truth_box_area"]["medium"]["recall"] == pytest.approx(1.0)


def test_coco_specimen_split_requires_each_class_in_two_physical_groups(tmp_path):
    root, annotations = _make_coco(tmp_path, "rare", ["cell-a", "cell-b", "cell-c"])
    payload = json.loads(annotations.read_text())
    payload["annotations"] = [
        item for item in payload["annotations"]
        if not (item["category_id"] == 4 and item["image_id"] != 1)
    ]
    annotations.write_text(json.dumps(payload), encoding="utf-8")
    dataset = COCOBBoxDataset(root, annotations)
    with pytest.raises(COCOAnnotationError, match="at least two distinct specimen groups"):
        split_by_specimen_group(dataset, seed=1)
