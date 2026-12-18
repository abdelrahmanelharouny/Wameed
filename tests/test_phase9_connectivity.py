from __future__ import annotations

import numpy as np
import pytest

from wameed.electrical.connectivity import analyze_topology


def test_contiguous_finger_touching_busbar_is_only_an_observation():
    fingers = np.zeros((12, 16), dtype=np.uint8)
    busbars = np.zeros_like(fingers)
    busbars[:, 7] = 1
    fingers[5, 2:8] = 1
    result = analyze_topology(fingers, busbars)
    assert result["observed"]["conductor_component_count"] == 1
    assert result["components"][0]["touches_observed_busbar_pixels"] is True
    assert result["electrical_state"] == "NOT_MEASURED"
    assert result["c06_asserted"] is False
    assert result["review_status"] == "REVIEW_REQUIRED"


def test_finger_not_touching_busbar_is_candidate_not_disconnection_claim():
    fingers = np.zeros((12, 16), dtype=np.uint8)
    busbars = np.zeros_like(fingers)
    busbars[:, 12] = 1
    fingers[5, 2:8] = 1
    result = analyze_topology(fingers, busbars)
    assert result["observed"]["conductor_component_count"] == 2
    assert result["candidate_components_not_touching_busbar_pixels"]
    assert result["electrical_state"] == "NOT_MEASURED"
    assert result["c06_asserted"] is False


def test_reviewed_interruption_mask_splits_pixel_topology():
    fingers = np.zeros((12, 16), dtype=np.uint8)
    busbars = np.zeros_like(fingers)
    busbars[:, 2] = 1
    fingers[5, 2:13] = 1
    interruption = np.zeros_like(fingers)
    interruption[5, 7] = 1
    result = analyze_topology(
        fingers, busbars, reviewed_interruption_mask=interruption
    )
    assert result["input_semantics"]["reviewed_interruption_mask_used"] is True
    assert result["observed"]["conductor_component_count"] == 2
    assert result["c06_asserted"] is False
    assert result["electrical_state"] == "NOT_MEASURED"


def test_topology_rejects_shape_mismatch_and_invalid_connectivity():
    with pytest.raises(ValueError, match="identical dimensions"):
        analyze_topology(np.zeros((2, 3)), np.zeros((3, 2)))
    with pytest.raises(ValueError, match="either 4 or 8"):
        analyze_topology(np.zeros((2, 3)), np.zeros((2, 3)), connectivity=6)
