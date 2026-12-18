"""Explicit image-topology graph for fingers, busbars and observed interruptions."""
from __future__ import annotations

from collections import deque

import numpy as np
from skimage.measure import label


class ConductorGraphError(ValueError):
    """Raised when conductor masks cannot define a valid graph."""


def _mask(value, name: str) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2 or array.size == 0:
        raise ConductorGraphError(f"{name} must be a non-empty 2D mask")
    if np.issubdtype(array.dtype, np.floating) and not np.isfinite(array).all():
        raise ConductorGraphError(f"{name} contains non-finite values")
    return array > 0


def _regions(binary: np.ndarray, connectivity: int) -> tuple[np.ndarray, list[dict]]:
    labels = label(binary, connectivity=1 if connectivity == 4 else 2, background=0)
    records = []
    for component_id in range(1, int(labels.max()) + 1):
        rows, columns = np.where(labels == component_id)
        if not len(rows):
            continue
        records.append({
            "component_id": component_id,
            "pixel_count": int(len(rows)),
            "bbox_xyxy": [
                int(columns.min()), int(rows.min()),
                int(columns.max()) + 1, int(rows.max()) + 1,
            ],
            "centroid_xy_pixels": [
                float(columns.mean() + 0.5), float(rows.mean() + 0.5)
            ],
        })
    records.sort(
        key=lambda item: (
            item["centroid_xy_pixels"][1],
            item["centroid_xy_pixels"][0],
        )
    )
    return labels, records


def _shortest_path(adjacency: dict[str, set[str]], start: str, end: str) -> list[str] | None:
    queue = deque([start])
    previous: dict[str, str | None] = {start: None}
    while queue:
        current = queue.popleft()
        if current == end:
            path = []
            node: str | None = current
            while node is not None:
                path.append(node)
                node = previous[node]
            return list(reversed(path))
        for neighbour in sorted(adjacency.get(current, set())):
            if neighbour not in previous:
                previous[neighbour] = current
                queue.append(neighbour)
    return None


def analyze_conductor_graph(
    finger_mask,
    busbar_mask,
    *,
    reviewed_interruption_mask=None,
    connectivity: int = 8,
) -> dict:
    """Build a bipartite graph and test visible paths between busbar regions.

    Finger and busbar components become graph nodes. A graph edge means their
    segmented pixels touch under the chosen 4/8-neighbour rule. This is an
    image-topology relation only; it does not establish electrical continuity.
    """
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    fingers = _mask(finger_mask, "finger_mask")
    busbars = _mask(busbar_mask, "busbar_mask")
    if fingers.shape != busbars.shape:
        raise ConductorGraphError("finger and busbar masks must have identical dimensions")

    interruption = None
    if reviewed_interruption_mask is not None:
        interruption = _mask(reviewed_interruption_mask, "reviewed_interruption_mask")
        if interruption.shape != fingers.shape:
            raise ConductorGraphError("reviewed interruption mask dimensions must match")
        fingers = fingers & ~interruption
        busbars = busbars & ~interruption

    from scipy.ndimage import binary_dilation

    busbar_labels, busbar_records = _regions(busbars, connectivity)
    finger_only = fingers & ~busbars
    finger_labels, finger_records = _regions(finger_only, connectivity)

    nodes: list[dict] = []
    adjacency: dict[str, set[str]] = {}
    busbar_ids: list[str] = []
    finger_ids: list[str] = []
    for index, record in enumerate(busbar_records, start=1):
        node_id = f"B{index:03d}"
        busbar_ids.append(node_id)
        nodes.append({
            "node_id": node_id,
            "kind": "observed_busbar_region",
            "component_id": record["component_id"],
            "pixel_count": record["pixel_count"],
            "bbox_xyxy": record["bbox_xyxy"],
            "centroid_xy_pixels": record["centroid_xy_pixels"],
        })
        adjacency[node_id] = set()
    for index, record in enumerate(finger_records, start=1):
        node_id = f"F{index:04d}"
        finger_ids.append(node_id)
        nodes.append({
            "node_id": node_id,
            "kind": "observed_finger_segment",
            "component_id": record["component_id"],
            "pixel_count": record["pixel_count"],
            "bbox_xyxy": record["bbox_xyxy"],
            "centroid_xy_pixels": record["centroid_xy_pixels"],
        })
        adjacency[node_id] = set()

    edges = []
    footprint = np.ones((3, 3), dtype=bool) if connectivity == 8 else np.asarray(
        [[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=bool
    )
    busbar_label_to_node = {
        record["component_id"]: busbar_ids[index]
        for index, record in enumerate(busbar_records)
    }
    finger_label_to_node = {
        record["component_id"]: finger_ids[index]
        for index, record in enumerate(finger_records)
    }

    for record in finger_records:
        component_id = record["component_id"]
        component = finger_labels == component_id
        neighbourhood = binary_dilation(component, structure=footprint)
        touched = sorted(
            int(value)
            for value in np.unique(busbar_labels[neighbourhood])
            if int(value) != 0
        )
        finger_node = finger_label_to_node[component_id]
        for busbar_component_id in touched:
            busbar_node = busbar_label_to_node[busbar_component_id]
            contact_pixels = int(np.count_nonzero(
                neighbourhood & (busbar_labels == busbar_component_id)
            ))
            edges.append({
                "source": finger_node,
                "target": busbar_node,
                "relation": "segmented_pixels_touch",
                "contact_pixel_count": contact_pixels,
            })
            adjacency[finger_node].add(busbar_node)
            adjacency[busbar_node].add(finger_node)

    paths = []
    connected_pairs = []
    disconnected_pairs = []
    for left_index, left in enumerate(busbar_ids):
        for right in busbar_ids[left_index + 1:]:
            path = _shortest_path(adjacency, left, right)
            item = {
                "from_busbar": left,
                "to_busbar": right,
                "visible_graph_path_exists": path is not None,
                "shortest_path_node_ids": path,
                "electrical_state": "NOT_MEASURED",
            }
            paths.append(item)
            if path is None:
                disconnected_pairs.append([left, right])
            else:
                connected_pairs.append([left, right])

    node_lookup = {node["node_id"]: node for node in nodes}
    visited_nodes: set[str] = set()
    connected_components = []
    for start in sorted(adjacency):
        if start in visited_nodes:
            continue
        queue = deque([start])
        visited_nodes.add(start)
        component_node_ids = []
        while queue:
            current = queue.popleft()
            component_node_ids.append(current)
            for neighbour in sorted(adjacency[current]):
                if neighbour not in visited_nodes:
                    visited_nodes.add(neighbour)
                    queue.append(neighbour)
        component_node_ids.sort()
        component_edges = [
            edge for edge in edges
            if edge["source"] in component_node_ids
            and edge["target"] in component_node_ids
        ]
        connected_components.append({
            "component_id": f"G{len(connected_components) + 1:03d}",
            "node_ids": component_node_ids,
            "busbar_node_ids": [
                node_id for node_id in component_node_ids
                if node_lookup[node_id]["kind"] == "observed_busbar_region"
            ],
            "finger_segment_node_ids": [
                node_id for node_id in component_node_ids
                if node_lookup[node_id]["kind"] == "observed_finger_segment"
            ],
            "edge_count": len(component_edges),
            "isolated": len(component_edges) == 0,
        })

    return {
        "schema_version": "wameed.conductor-graph.v1",
        "input_semantics": {
            "finger_mask": "human-reviewed or model-reviewed observed finger metallization",
            "busbar_mask": "human-reviewed or model-reviewed observed busbar metallization",
            "reviewed_interruption_mask_used": interruption is not None,
            "generic_crack_mask_is_not_an_interruption_mask": True,
        },
        "connectivity": connectivity,
        "graph": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": nodes,
            "edges": edges,
        },
        "connected_components": connected_components,
        "connected_component_count": len(connected_components),
        "busbar_pair_paths": paths,
        "visible_connected_busbar_pairs": connected_pairs,
        "visible_unconnected_busbar_pairs": disconnected_pairs,
        "isolated_finger_segment_nodes": [
            node_id for node_id in finger_ids if not adjacency[node_id]
        ],
        "observed_counts": {
            "busbar_regions": len(busbar_ids),
            "finger_segments_after_reviewed_exclusions": len(finger_ids),
            "interruption_pixels_excluded": (
                int(np.count_nonzero(interruption)) if interruption is not None else 0
            ),
        },
        "review_status": "REVIEW_REQUIRED",
        "electrical_state": "NOT_MEASURED",
        "c06_asserted": False,
        "interpretation_limit": (
            "A graph path is a relationship between segmented image components, "
            "not proof of low-resistance electrical continuity. No path may be "
            "caused by occlusion, segmentation error, image quality or annotation "
            "error. Electrical claims require independent I-V/continuity evidence."
        ),
    }
