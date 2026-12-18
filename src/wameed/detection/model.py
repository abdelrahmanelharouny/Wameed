"""Scratch-initialized Faster R-CNN with small-object-oriented anchors."""
from __future__ import annotations


def build_faster_rcnn(
    *,
    num_classes: int = 2,
    min_size: int = 640,
    max_size: int = 960,
):
    """Build Faster R-CNN without downloading weights.

    num_classes includes background. Pass two for the legacy binary baseline or
    (number of foreground categories + one) for reviewed multi-class labels.
    """
    if num_classes < 2:
        raise ValueError("num_classes must include background and at least one foreground class")
    if min_size < 64 or max_size < min_size:
        raise ValueError("invalid Faster R-CNN resize bounds")
    try:
        from torchvision.models.detection import fasterrcnn_resnet50_fpn
        from torchvision.models.detection.rpn import AnchorGenerator
    except Exception as exc:  # pragma: no cover - environment-specific optional dependency
        raise ImportError(
            "Phase 6 requires the optional detection dependencies: "
            "pip install -e '.[detection]'"
        ) from exc

    anchor_sizes = (
        (4, 8, 16, 32, 64),
        (8, 16, 32, 64, 128),
        (16, 32, 64, 128, 256),
        (32, 64, 128, 256, 512),
        (64, 128, 256, 512, 1024),
    )
    aspect_ratios = ((0.25, 0.5, 1.0, 2.0, 4.0),) * 5
    anchors = AnchorGenerator(sizes=anchor_sizes, aspect_ratios=aspect_ratios)
    return fasterrcnn_resnet50_fpn(
        weights=None,
        weights_backbone=None,
        num_classes=num_classes,
        rpn_anchor_generator=anchors,
        min_size=min_size,
        max_size=max_size,
        box_detections_per_img=100,
        box_score_thresh=0.001,
        rpn_pre_nms_top_n_train=2000,
        rpn_post_nms_top_n_train=1000,
        rpn_pre_nms_top_n_test=1000,
        rpn_post_nms_top_n_test=500,
    )
