"""Dependency-light metrics for one-class bounding-box detection."""
from __future__ import annotations

import numpy as np


def box_iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """IoU between one XYXY box and a collection of XYXY boxes."""
    candidate = np.asarray(box, dtype=np.float64).reshape(1, 4)
    others = np.asarray(boxes, dtype=np.float64).reshape(-1, 4)
    if not len(others):
        return np.zeros((0,), dtype=np.float64)
    left_top = np.maximum(candidate[:, :2], others[:, :2])
    right_bottom = np.minimum(candidate[:, 2:], others[:, 2:])
    intersection_wh = np.maximum(right_bottom - left_top, 0.0)
    intersection = intersection_wh[:, 0] * intersection_wh[:, 1]
    area_a = np.maximum(candidate[0, 2] - candidate[0, 0], 0.0) * np.maximum(
        candidate[0, 3] - candidate[0, 1], 0.0
    )
    area_b = np.maximum(others[:, 2] - others[:, 0], 0.0) * np.maximum(
        others[:, 3] - others[:, 1], 0.0
    )
    union = area_a + area_b - intersection
    return np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)


def _average_precision(tp: np.ndarray, fp: np.ndarray, n_ground_truth: int) -> float:
    if n_ground_truth <= 0:
        raise ValueError("AP is undefined when the evaluation set contains no ground-truth boxes")
    if len(tp) == 0:
        return 0.0
    cumulative_tp = np.cumsum(tp, dtype=np.float64)
    cumulative_fp = np.cumsum(fp, dtype=np.float64)
    recall = cumulative_tp / float(n_ground_truth)
    precision = cumulative_tp / np.maximum(cumulative_tp + cumulative_fp, 1e-12)
    precision_envelope = np.maximum.accumulate(precision[::-1])[::-1]
    samples = np.linspace(0.0, 1.0, 101)
    interpolated = [
        float(precision_envelope[recall >= level].max()) if np.any(recall >= level) else 0.0
        for level in samples
    ]
    return float(np.mean(interpolated))


def _validate_inputs(predictions: list[dict], targets: list[np.ndarray]) -> int:
    if len(predictions) != len(targets) or not targets:
        raise ValueError("predictions and targets must have the same non-zero image count")
    n_ground_truth = 0
    for index, (prediction, target) in enumerate(zip(predictions, targets)):
        boxes = np.asarray(prediction.get("boxes", []), dtype=np.float64).reshape(-1, 4)
        scores = np.asarray(prediction.get("scores", []), dtype=np.float64).reshape(-1)
        gt = np.asarray(target, dtype=np.float64).reshape(-1, 4)
        if len(boxes) != len(scores):
            raise ValueError(f"prediction boxes/scores mismatch for image {index}")
        if not np.isfinite(boxes).all() or not np.isfinite(scores).all() or not np.isfinite(gt).all():
            raise ValueError(f"non-finite boxes or scores for image {index}")
        if np.any(boxes[:, 2:] <= boxes[:, :2]) or np.any(gt[:, 2:] <= gt[:, :2]):
            raise ValueError(f"degenerate XYXY box for image {index}")
        if np.any((scores < 0) | (scores > 1)):
            raise ValueError(f"prediction scores must be within [0, 1] for image {index}")
        n_ground_truth += len(gt)
    if n_ground_truth == 0:
        raise ValueError("evaluation split must contain at least one ground-truth defect region")
    return n_ground_truth


def _match_at_score_threshold(
    predictions: list[dict], targets: list[np.ndarray], iou_threshold: float, score_threshold: float
) -> tuple[int, int, int]:
    true_positive = false_positive = false_negative = 0
    for prediction, raw_gt in zip(predictions, targets):
        boxes = np.asarray(prediction.get("boxes", []), dtype=np.float64).reshape(-1, 4)
        scores = np.asarray(prediction.get("scores", []), dtype=np.float64).reshape(-1)
        gt = np.asarray(raw_gt, dtype=np.float64).reshape(-1, 4)
        order = np.argsort(-scores)
        used: set[int] = set()
        for pred_index in order:
            if scores[pred_index] < score_threshold:
                continue
            overlaps = box_iou(boxes[pred_index], gt)
            if len(overlaps):
                candidates = np.argsort(-overlaps)
                best_available = next(
                    (int(index) for index in candidates
                     if overlaps[index] >= iou_threshold and int(index) not in used),
                    None,
                )
                if best_available is not None:
                    used.add(best_available)
                    true_positive += 1
                    continue
            false_positive += 1
        false_negative += len(gt) - len(used)
    return true_positive, false_positive, false_negative


def evaluate_binary_detection(
    predictions: list[dict],
    targets: list[np.ndarray],
    *,
    score_threshold: float = 0.50,
) -> dict:
    """Evaluate derived one-class defect-region boxes.

    AP is computed by global score ranking with one-to-one greedy IoU matching.
    AP50:95 is the mean of AP at IoU 0.50, 0.55, ..., 0.95. Precision/recall/F1
    are separately reported at the explicit score and IoU thresholds below.
    """
    if not 0.0 <= score_threshold <= 1.0:
        raise ValueError("score_threshold must be in [0, 1]")
    n_ground_truth = _validate_inputs(predictions, targets)
    ap_by_iou = {}
    all_rows = []
    for image_index, prediction in enumerate(predictions):
        boxes = np.asarray(prediction.get("boxes", []), dtype=np.float64).reshape(-1, 4)
        scores = np.asarray(prediction.get("scores", []), dtype=np.float64).reshape(-1)
        all_rows.extend((float(scores[i]), image_index, boxes[i]) for i in range(len(scores)))

    for threshold_index in range(10):
        iou_threshold = round(0.50 + threshold_index * 0.05, 2)
        used_by_image = [set() for _ in targets]
        tp_flags, fp_flags = [], []
        for _, image_index, box in sorted(all_rows, key=lambda item: -item[0]):
            gt = np.asarray(targets[image_index], dtype=np.float64).reshape(-1, 4)
            overlaps = box_iou(box, gt)
            if len(overlaps):
                order = np.argsort(-overlaps)
                match = next(
                    (int(i) for i in order if overlaps[i] >= iou_threshold
                     and int(i) not in used_by_image[image_index]),
                    None,
                )
            else:
                match = None
            if match is None:
                tp_flags.append(0.0)
                fp_flags.append(1.0)
            else:
                used_by_image[image_index].add(match)
                tp_flags.append(1.0)
                fp_flags.append(0.0)
        ap_by_iou[f"{iou_threshold:.2f}"] = _average_precision(
            np.asarray(tp_flags), np.asarray(fp_flags), n_ground_truth
        )

    tp, fp, fn = _match_at_score_threshold(predictions, targets, 0.50, score_threshold)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "task": "single-class defect-region detection",
        "class_name": "defect_region",
        "n_images": len(targets),
        "n_images_with_ground_truth": sum(
            bool(len(np.asarray(target).reshape(-1, 4))) for target in targets
        ),
        "n_ground_truth_boxes": n_ground_truth,
        "score_threshold_for_prf": float(score_threshold),
        "iou_threshold_for_prf": 0.50,
        "precision_at_0.50": float(precision),
        "recall_at_0.50": float(recall),
        "f1_at_0.50": float(f1),
        "AP50": float(ap_by_iou["0.50"]),
        "AP50_95": float(np.mean(list(ap_by_iou.values()))),
        "AP_by_IoU": ap_by_iou,
        "matching": "global score-ranked, one-to-one greedy IoU matching; 101-point interpolated AP",
    }
