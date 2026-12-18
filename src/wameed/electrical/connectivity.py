"""Conservative pixel-topology analysis for PV metallization masks.

Pixel connectivity is evidence about observed image geometry only. This module
never asserts electrical continuity/disconnection or creates a C06 diagnosis.
"""
from __future__ import annotations

import numpy as np
from skimage.measure import label


def _binary_mask(value, name: str) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2 or array.size == 0:
        raise ValueError(f"{name} must be a non-empty 2D mask")
    if np.issubdtype(array.dtype, np.floating) and not np.isfinite(array).all():
        raise ValueError(f"{name} contains non-finite values")
    return array > 0


def analyze_topology(
    finger_mask,
    busbar_mask,
    *,
    reviewed_interruption_mask=None,
    connectivity: int = 8,
) -> dict:
    """Summarize pixel-connected conductor components against observed busbars.

    The optional interruption mask must be an independently reviewed
    metallization-interruption annotation. Generic defect or crack masks are
    not valid substitutes. Excluded pixels only define a topology hypothesis;
    the result remains a review candidate, not electrical evidence.
    """
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be either 4 or 8")
    fingers = _binary_mask(finger_mask, "finger_mask")
    busbars = _binary_mask(busbar_mask, "busbar_mask")
    if fingers.shape != busbars.shape:
        raise ValueError("finger_mask and busbar_mask must have identical dimensions")

    interruption = None
    if reviewed_interruption_mask is not None:
        interruption = _binary_mask(
            reviewed_interruption_mask, "reviewed_interruption_mask"
        )
        if interruption.shape != fingers.shape:
            raise ValueError("reviewed_interruption_mask dimensions must match conductor masks")

    conductor = fingers | busbars
    if interruption is not None:
        conductor &= ~interruption

    structure = 1 if connectivity == 4 else 2
    component_labels = label(conductor, connectivity=structure, background=0)
    busbar_component_ids = {
        int(value) for value in np.unique(component_labels[busbars & conductor])
        if int(value) != 0
    }
    busbar_regions = label(busbars, connectivity=structure, background=0)

    components = []
    for component_id in range(1, int(component_labels.max()) + 1):
        rows, columns = np.where(component_labels == component_id)
        if not len(rows):
            continue
        component = component_labels == component_id
        touches_busbar = component_id in busbar_component_ids
        components.append({
            "component_id": int(component_id),
            "pixel_count": int(len(rows)),
            "finger_pixel_count": int(np.count_nonzero(fingers & component)),
            "busbar_pixel_count": int(np.count_nonzero(busbars & component)),
            "bbox_xyxy": [
                int(columns.min()), int(rows.min()),
                int(columns.max()) + 1, int(rows.max()) + 1,
            ],
            "touches_observed_busbar_pixels": bool(touches_busbar),
            "pixel_topology_candidate": (
                "touches_observed_busbar" if touches_busbar
                else "does_not_touch_observed_busbar"
            ),
            "electrical_state": "NOT_MEASURED",
        })
    components.sort(key=lambda item: (-item["pixel_count"], item["component_id"]))

    return {
        "schema_version": "wameed.topology-observation.v1",
        "input_semantics": {
            "finger_mask": "observed A03 metallization mask",
            "busbar_mask": "observed A02 metallization mask",
            "reviewed_interruption_mask_used": interruption is not None,
            "generic_defect_mask_allowed": False,
        },
        "image_shape_hw": [int(fingers.shape[0]), int(fingers.shape[1])],
        "connectivity": int(connectivity),
        "observed": {
            "finger_pixels": int(np.count_nonzero(fingers)),
            "busbar_pixels": int(np.count_nonzero(busbars)),
            "reviewed_interruption_pixels": (
                int(np.count_nonzero(interruption)) if interruption is not None else 0
            ),
            "conductor_pixels_after_reviewed_exclusions": int(np.count_nonzero(conductor)),
            "busbar_region_count": int(busbar_regions.max()),
            "conductor_component_count": int(len(components)),
        },
        "components": components,
        "candidate_components_not_touching_busbar_pixels": [
            item["component_id"] for item in components
            if not item["touches_observed_busbar_pixels"]
        ],
        "review_status": "REVIEW_REQUIRED",
        "electrical_state": "NOT_MEASURED",
        "c06_asserted": False,
        "interpretation_limit": (
            "Pixel connectivity cannot prove electrical continuity. A candidate "
            "may reflect segmentation gaps, occlusion, image quality, geometry, "
            "or annotation error. C06 requires independent review and/or measurement."
        ),
    }
