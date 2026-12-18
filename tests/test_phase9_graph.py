from __future__ import annotations

import numpy as np
import pytest

from wameed.electrical.graph import ConductorGraphError, analyze_conductor_graph


def _two_busbars_with_one_finger():
    fingers = np.zeros((32, 32), dtype=np.uint8)
    busbars = np.zeros_like(fingers)
    busbars[4, 4:28] = 1
    busbars[27, 4:28] = 1
    fingers[5:27, 14] = 1
    return fingers, busbars


def test_graph_connects_two_busbars_through_one_observed_finger():
    fingers, busbars = _two_busbars_with_one_finger()
    result = analyze_conductor_graph(fingers, busbars)
    assert result["graph"]["node_count"] == 3
    assert result["graph"]["edge_count"] == 2
    assert result["connected_component_count"] == 1
    assert result["connected_components"][0]["node_ids"] == ["B001", "B002", "F0001"]
    assert result["visible_connected_busbar_pairs"] == [["B001", "B002"]]
    assert result["busbar_pair_paths"][0]["shortest_path_node_ids"] == [
        "B001", "F0001", "B002"
    ]
    assert result["electrical_state"] == "NOT_MEASURED"
    assert result["c06_asserted"] is False


def test_reviewed_interruption_splits_visible_path_between_busbars():
    fingers, busbars = _two_busbars_with_one_finger()
    interruption = np.zeros_like(fingers)
    interruption[15, 14] = 1
    result = analyze_conductor_graph(
        fingers, busbars, reviewed_interruption_mask=interruption
    )
    assert result["graph"]["edge_count"] == 2
    assert result["connected_component_count"] == 2
    assert all(component["edge_count"] == 1 for component in result["connected_components"])
    assert result["visible_unconnected_busbar_pairs"] == [["B001", "B002"]]
    assert result["observed_counts"]["finger_segments_after_reviewed_exclusions"] == 2
    assert result["c06_asserted"] is False


def test_graph_rejects_invalid_or_mismatched_masks():
    with pytest.raises(ConductorGraphError, match="identical dimensions"):
        analyze_conductor_graph(np.zeros((4, 4)), np.zeros((5, 5)))
    with pytest.raises(ValueError, match="4 or 8"):
        analyze_conductor_graph(np.zeros((4, 4)), np.zeros((4, 4)), connectivity=6)
