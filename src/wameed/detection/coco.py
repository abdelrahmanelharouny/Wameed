"""Reviewed multi-class COCO detection data and evaluation contracts."""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
from PIL import Image

from .metrics import box_iou, evaluate_binary_detection

PHASE6_CLASSES = (
    "micro_crack",
    "finger_interruption",
    "busbar_defect",
    "dark_inactive_region",
)
_SIZE_BINS = {
    "small": (0.0, 32.0**2),
    "medium": (32.0**2, 96.0**2),
    "large": (96.0**2, float("inf")),
}


class COCOAnnotationError(ValueError):
    """Raised when the reviewed COCO annotation contract is invalid."""


class COCOBBoxDataset:
    """Strict COCO bounding-box dataset for PV EL defect classes.

    The images entries must also carry specimen_group. This project extension
    prevents crops from the same physical specimen leaking across partitions.
    """

    def __init__(
        self,
        image_root: str | Path,
        annotation_file: str | Path,
        *,
        required_classes: tuple[str, ...] = PHASE6_CLASSES,
    ) -> None:
        self.image_root = Path(image_root).expanduser().resolve()
        if not self.image_root.is_dir():
            raise COCOAnnotationError(f"image root does not exist: {self.image_root}")
        annotation_path = Path(annotation_file).expanduser().resolve()
        try:
            payload = json.loads(annotation_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise COCOAnnotationError(f"cannot read COCO annotation file: {exc}") from exc

        categories = payload.get("categories")
        images = payload.get("images")
        annotations = payload.get("annotations")
        if not isinstance(categories, list) or not categories:
            raise COCOAnnotationError("COCO categories must be a non-empty list")
        if not isinstance(images, list) or not images:
            raise COCOAnnotationError("COCO images must be a non-empty list")
        if not isinstance(annotations, list):
            raise COCOAnnotationError("COCO annotations must be a list")

        category_by_id: dict[int, str] = {}
        names: list[str] = []
        for item in categories:
            try:
                category_id = int(item["id"])
                name = str(item["name"]).strip()
            except (KeyError, TypeError, ValueError) as exc:
                raise COCOAnnotationError("each category needs integer id and non-empty name") from exc
            if category_id <= 0 or not name or category_id in category_by_id or name in names:
                raise COCOAnnotationError(f"invalid or duplicate COCO category: {item}")
            category_by_id[category_id] = name
            names.append(name)
        missing = sorted(set(required_classes) - set(names))
        if missing:
            raise COCOAnnotationError(
                f"required reviewed PV defect categories are missing: {missing}"
            )
        ordered_names = [name for name in required_classes if name in names]
        ordered_names.extend(sorted(set(names) - set(ordered_names)))
        self.class_names = tuple(ordered_names)
        self.category_to_label = {
            category_id: self.class_names.index(name) + 1
            for category_id, name in category_by_id.items()
        }
        self.label_to_name = {index + 1: name for index, name in enumerate(self.class_names)}

        self.images: list[dict] = []
        self.image_id_to_index: dict[int, int] = {}
        self.annotations_by_image: dict[int, list[dict]] = {}
        seen_image_ids: set[int] = set()
        for record in images:
            try:
                image_id = int(record["id"])
                file_name = str(record["file_name"])
                width, height = int(record["width"]), int(record["height"])
                specimen_group = str(record["specimen_group"]).strip()
            except (KeyError, TypeError, ValueError) as exc:
                raise COCOAnnotationError(
                    "each COCO image needs id, file_name, width, height and specimen_group"
                ) from exc
            if image_id in seen_image_ids or width < 1 or height < 1 or not specimen_group:
                raise COCOAnnotationError(f"invalid or duplicate COCO image record: {record}")
            relative_path = Path(file_name)
            if relative_path.is_absolute():
                raise COCOAnnotationError("COCO file_name must be relative to image_root")
            image_path = (self.image_root / relative_path).resolve()
            try:
                image_path.relative_to(self.image_root)
            except ValueError as exc:
                raise COCOAnnotationError("COCO file_name escapes image_root") from exc
            if not image_path.is_file():
                raise COCOAnnotationError(f"COCO image is missing: {image_path}")
            normalized = dict(record)
            normalized.update({
                "id": image_id,
                "file_name": file_name,
                "width": width,
                "height": height,
                "specimen_group": specimen_group,
                "_path": image_path,
            })
            self.image_id_to_index[image_id] = len(self.images)
            self.images.append(normalized)
            self.annotations_by_image[image_id] = []
            seen_image_ids.add(image_id)

        seen_annotation_ids: set[int] = set()
        for index, annotation in enumerate(annotations):
            try:
                annotation_id = int(annotation.get("id", index + 1))
                image_id = int(annotation["image_id"])
                category_id = int(annotation["category_id"])
                x, y, width, height = (float(value) for value in annotation["bbox"])
            except (KeyError, TypeError, ValueError) as exc:
                raise COCOAnnotationError(f"invalid COCO annotation at index {index}") from exc
            if annotation_id in seen_annotation_ids:
                raise COCOAnnotationError(f"duplicate annotation id: {annotation_id}")
            seen_annotation_ids.add(annotation_id)
            if image_id not in self.annotations_by_image:
                raise COCOAnnotationError(f"annotation refers to unknown image_id {image_id}")
            if category_id not in self.category_to_label:
                raise COCOAnnotationError(f"annotation refers to unknown category_id {category_id}")
            if not np.isfinite([x, y, width, height]).all() or width <= 0 or height <= 0:
                raise COCOAnnotationError(f"annotation has an invalid bbox: {annotation}")
            image = self.images[self.image_id_to_index[image_id]]
            if x < 0 or y < 0 or x + width > image["width"] + 1e-6 or y + height > image["height"] + 1e-6:
                raise COCOAnnotationError(
                    f"bbox exceeds image {image_id} boundaries: {annotation['bbox']}"
                )
            self.annotations_by_image[image_id].append({
                "bbox_xyxy": [x, y, x + width, y + height],
                "label": self.category_to_label[category_id],
                "iscrowd": int(annotation.get("iscrowd", 0)),
            })

        self.category_counts = {
            name: sum(
                row["label"] == label
                for records in self.annotations_by_image.values()
                for row in records
            )
            for label, name in self.label_to_name.items()
        }
        if not any(self.category_counts.values()):
            raise COCOAnnotationError("COCO annotation file contains no bounding boxes")

    def __len__(self) -> int:
        return len(self.images)

    def __getitem__(self, index: int):
        import torch

        record = self.images[index]
        try:
            with Image.open(record["_path"]) as source:
                image = source.convert("RGB")
                if image.size != (record["width"], record["height"]):
                    raise COCOAnnotationError(
                        f"stored dimensions do not match COCO metadata for {record['file_name']}"
                    )
                array = np.asarray(image, dtype=np.uint8).copy()
        except COCOAnnotationError:
            raise
        except Exception as exc:
            raise COCOAnnotationError(f"failed to decode {record['file_name']}: {exc}") from exc

        rows = self.annotations_by_image[record["id"]]
        boxes = np.asarray([row["bbox_xyxy"] for row in rows], dtype=np.float32).reshape(-1, 4)
        labels = np.asarray([row["label"] for row in rows], dtype=np.int64)
        areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
        target = {
            "boxes": torch.as_tensor(boxes, dtype=torch.float32),
            "labels": torch.as_tensor(labels, dtype=torch.int64),
            "image_id": torch.tensor(record["id"], dtype=torch.int64),
            "area": torch.as_tensor(areas, dtype=torch.float32),
            "iscrowd": torch.as_tensor(
                [row["iscrowd"] for row in rows], dtype=torch.int64
            ),
        }
        tensor = torch.from_numpy(array).permute(2, 0, 1).float() / 255.0
        return tensor, target

    @property
    def specimen_groups(self) -> list[str]:
        return [record["specimen_group"] for record in self.images]


def split_by_specimen_group(
    dataset: COCOBBoxDataset,
    *,
    seed: int = 42,
    validation_fraction: float = 0.20,
) -> tuple[list[int], list[int], list[str], list[str]]:
    """Split whole physical specimens; image-level fallback is forbidden."""
    if not 0.10 <= validation_fraction <= 0.35:
        raise ValueError("validation_fraction must be between 0.10 and 0.35")
    group_to_indices: dict[str, list[int]] = {}
    for index, group in enumerate(dataset.specimen_groups):
        group_to_indices.setdefault(group, []).append(index)
    groups = sorted(group_to_indices)
    if len(groups) < 3:
        raise COCOAnnotationError(
            "at least three distinct specimen_group values are required for train/validation"
        )
    rng = random.Random(seed)
    count = max(1, min(len(groups) - 2, round(len(groups) * validation_fraction)))
    group_labels = {
        group: {
            row["label"]
            for index in group_to_indices[group]
            for row in dataset.annotations_by_image[dataset.images[index]["id"]]
        }
        for group in groups
    }
    all_labels = set(dataset.label_to_name)
    for label in sorted(all_labels):
        supporting_groups = [group for group in groups if label in group_labels[group]]
        if len(supporting_groups) < 2:
            class_name = dataset.label_to_name[label]
            raise COCOAnnotationError(
                f"class {class_name!r} must occur in at least two distinct specimen groups "
                "so both training and validation can represent it"
            )

    # Greedy multi-label group stratification: cover every class in validation
    # while leaving at least one specimen group for training.
    remaining = groups.copy()
    rng.shuffle(remaining)
    validation_selected: list[str] = []
    covered_labels: set[int] = set()
    while covered_labels != all_labels and len(validation_selected) < count:
        candidates = [
            group for group in remaining
            if group_labels[group] - covered_labels
        ]
        if not candidates:
            break
        chosen = max(
            candidates,
            key=lambda group: (
                len(group_labels[group] - covered_labels),
                len(group_labels[group]),
                -remaining.index(group),
            ),
        )
        validation_selected.append(chosen)
        covered_labels.update(group_labels[chosen])
        remaining.remove(chosen)
    if covered_labels != all_labels:
        missing = [
            dataset.label_to_name[label]
            for label in sorted(all_labels - covered_labels)
        ]
        raise COCOAnnotationError(
            "validation_fraction leaves too few specimen groups to represent all classes; "
            f"missing {missing}. Add independent specimens or increase validation_fraction."
        )
    if len(validation_selected) < count:
        validation_selected.extend(remaining[:count - len(validation_selected)])
    validation_groups = sorted(validation_selected)
    training_groups = sorted(set(groups) - set(validation_groups))
    train_indices = [i for group in training_groups for i in group_to_indices[group]]
    validation_indices = [i for group in validation_groups for i in group_to_indices[group]]
    if not train_indices or not validation_indices:
        raise COCOAnnotationError("specimen-wise split produced an empty partition")
    for partition_name, indices in (
        ("training", train_indices), ("validation", validation_indices)
    ):
        present_labels = {
            row["label"]
            for image_index in indices
            for row in dataset.annotations_by_image[dataset.images[image_index]["id"]]
        }
        missing_names = [
            dataset.label_to_name[label]
            for label in all_labels
            if label not in present_labels
        ]
        if missing_names:
            raise COCOAnnotationError(
                f"{partition_name} specimen groups do not contain annotations for classes: "
                f"{missing_names}"
            )
    return train_indices, validation_indices, training_groups, validation_groups


def _size_bin(area: float) -> str:
    if area < _SIZE_BINS["small"][1]:
        return "small"
    if area < _SIZE_BINS["medium"][1]:
        return "medium"
    return "large"


def evaluate_multiclass_detection(
    predictions: list[dict],
    targets: list[dict],
    class_names: tuple[str, ...],
    *,
    score_threshold: float = 0.50,
    iou_threshold: float = 0.50,
) -> dict:
    """Evaluate per-class AP and GT-size-binned recall (COCO pixel-area bands)."""
    if len(predictions) != len(targets) or not targets:
        raise ValueError("predictions and targets must have the same non-zero image count")
    if not class_names or not 0 <= score_threshold <= 1 or not 0 < iou_threshold <= 1:
        raise ValueError("invalid class names or evaluation thresholds")

    per_class: dict[str, dict] = {}
    for label, class_name in enumerate(class_names, start=1):
        binary_predictions = []
        binary_targets = []
        gt_count = 0
        for prediction, target in zip(predictions, targets):
            pred_boxes = np.asarray(prediction.get("boxes", []), dtype=np.float64).reshape(-1, 4)
            pred_scores = np.asarray(prediction.get("scores", []), dtype=np.float64).reshape(-1)
            pred_labels = np.asarray(prediction.get("labels", []), dtype=np.int64).reshape(-1)
            gt_boxes = np.asarray(target.get("boxes", []), dtype=np.float64).reshape(-1, 4)
            gt_labels = np.asarray(target.get("labels", []), dtype=np.int64).reshape(-1)
            if len(pred_boxes) != len(pred_scores) or len(pred_boxes) != len(pred_labels):
                raise ValueError("prediction boxes, scores and labels must align")
            if len(gt_boxes) != len(gt_labels):
                raise ValueError("target boxes and labels must align")
            predicted_mask = pred_labels == label
            target_mask = gt_labels == label
            selected_gt = gt_boxes[target_mask]
            gt_count += len(selected_gt)
            binary_predictions.append({
                "boxes": pred_boxes[predicted_mask],
                "scores": pred_scores[predicted_mask],
            })
            binary_targets.append(selected_gt)

        if gt_count:
            result = evaluate_binary_detection(
                binary_predictions, binary_targets, score_threshold=score_threshold
            )
            per_class[class_name] = result
        else:
            per_class[class_name] = {
                "n_ground_truth_boxes": 0,
                "AP50": None,
                "AP50_95": None,
                "precision_at_0.50": None,
                "recall_at_0.50": None,
                "f1_at_0.50": None,
                "status": "UNDEFINED_NO_GROUND_TRUTH",
            }

    size_recall: dict[str, dict] = {}
    for size_name in _SIZE_BINS:
        matched = total = 0
        for prediction, target in zip(predictions, targets):
            pred_boxes = np.asarray(prediction.get("boxes", []), dtype=np.float64).reshape(-1, 4)
            pred_scores = np.asarray(prediction.get("scores", []), dtype=np.float64).reshape(-1)
            pred_labels = np.asarray(prediction.get("labels", []), dtype=np.int64).reshape(-1)
            gt_boxes = np.asarray(target.get("boxes", []), dtype=np.float64).reshape(-1, 4)
            gt_labels = np.asarray(target.get("labels", []), dtype=np.int64).reshape(-1)
            selected_gt = []
            for box, label in zip(gt_boxes, gt_labels):
                area = float(max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1]))
                if _size_bin(area) == size_name:
                    selected_gt.append((box, int(label)))
            total += len(selected_gt)
            used: set[int] = set()
            for pred_index in np.argsort(-pred_scores):
                if pred_scores[pred_index] < score_threshold:
                    continue
                overlaps = []
                for gt_index, (gt_box, gt_label) in enumerate(selected_gt):
                    if gt_index in used or pred_labels[pred_index] != gt_label:
                        overlaps.append(0.0)
                    else:
                        overlaps.append(float(box_iou(pred_boxes[pred_index], gt_box[None, :])[0]))
                if overlaps and max(overlaps) >= iou_threshold:
                    chosen = int(np.argmax(overlaps))
                    used.add(chosen)
                    matched += 1
        size_recall[size_name] = {
            "ground_truth_boxes": total,
            "matched_boxes": matched,
            "recall": float(matched / total) if total else None,
            "area_definition": {
                "small": "area < 32^2 pixels",
                "medium": "32^2 <= area < 96^2 pixels",
                "large": "area >= 96^2 pixels",
            }[size_name],
        }

    defined = [value["AP50"] for value in per_class.values() if value["AP50"] is not None]
    defined_95 = [value["AP50_95"] for value in per_class.values() if value["AP50_95"] is not None]
    return {
        "task": "multi-class PV EL defect detection",
        "class_names": list(class_names),
        "per_class": per_class,
        "macro_AP50": float(np.mean(defined)) if defined else None,
        "macro_AP50_95": float(np.mean(defined_95)) if defined_95 else None,
        "recall_by_ground_truth_box_area": size_recall,
        "score_threshold_for_size_recall": float(score_threshold),
        "iou_threshold_for_size_recall": float(iou_threshold),
        "size_binning_note": (
            "COCO-style pixel-area bins; very elongated crack boxes may not be "
            "represented well by area alone, so per-class AP must also be reviewed."
        ),
    }
