"""Coordinate reference system & traceability chain (Phase 4.1, Workstream 2, D-016).

Four frames, one explicit convention everywhere:

==========  ==============================================================
Frame       Definition
==========  ==============================================================
ORIGINAL    pixel coordinates of the input image as loaded (x = column,
            y = row, origin top-left). The capture's own frame.
RECTIFIED   pixel coordinates of the perspective-corrected output image
            produced by ``geometry.rectify``.
CELL        pixel coordinates local to one extracted cell; origin = the
            cell's bounding-box top-left in RECTIFIED.
CROP        pixel coordinates local to a cropped patch (structure
            detection works on the cell *interior*, cropped by
            ``interior_margin_frac``); origin = the crop's top-left
            within CELL.
==========  ==============================================================

Valid chains:
- CROP -> CELL -> RECTIFIED are pure translations (offsets are recorded, never
  inferred).
- RECTIFIED -> ORIGINAL is a perspective mapping via the inverse homography
  H_inv (rectified -> original). It is valid ONLY when the rectification
  record is valid; otherwise the mapping is reported unavailable instead of
  being faked (honesty rule: never claim an original-coordinate mapping when
  the transformation chain is incomplete or invalid).

All public mapping functions return NEW arrays and never mutate inputs.
Serialization is JSON-safe (matrices become nested lists).
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

FRAME_ORIGINAL = "original_module"
FRAME_RECTIFIED = "rectified_module"
FRAME_CELL = "cell_local"
FRAME_CROP = "crop_local"

VALID = "valid"
INVALID = "invalid"
UNAVAILABLE = "unavailable"


def matrix_to_lists(H: np.ndarray | None, decimals: int = 8) -> list[list[float]] | None:
    """JSON-safe homography serialization (3x3 -> nested lists)."""
    if H is None:
        return None
    M = np.asarray(H, dtype=np.float64)
    return [[round(float(v), decimals) for v in row] for row in M]


class CoordinateTransform:
    """A validated point mapping between two frames backed by a homography.

    ``status`` is explicit and machine-readable:
    - ``valid``      : H present, finite, non-degenerate (|det| above eps);
                       mappings and round-trips allowed.
    - ``invalid``    : H present but numerically unusable (singular/unstable);
                       mappings REFUSED.
    - ``unavailable``: no H (e.g., rectification never ran); mappings REFUSED.
    """

    def __init__(self, H: np.ndarray | None = None, status: str = UNAVAILABLE,
                 reason: str | None = None,
                 from_frame: str = FRAME_RECTIFIED, to_frame: str = FRAME_ORIGINAL):
        self.H = None if H is None else np.asarray(H, dtype=np.float64).reshape(3, 3)
        self.status = status
        self.reason = reason
        self.from_frame = from_frame
        self.to_frame = to_frame

        # A caller-supplied "valid" flag must never override the matrix
        # diagnostics. Explicit INVALID remains sticky; otherwise a present
        # matrix is checked before any mapping can be claimed.
        if self.H is None:
            if self.status != INVALID:
                self.status = UNAVAILABLE
                self.reason = self.reason or "no transformation matrix is available"
        elif self.status != INVALID:
            self.status = VALID if self._is_usable() else INVALID
            if self.status == INVALID:
                self.reason = self.reason or "singular or numerically unstable matrix"

    # ------------------------------------------------------------ health
    def _is_usable(self) -> bool:
        if self.H is None or not np.all(np.isfinite(self.H)):
            return False
        det = float(np.linalg.det(self.H))
        return abs(det) > 1e-12

    @property
    def is_valid(self) -> bool:
        return self.status == VALID

    def diagnostics(self) -> dict:
        if self.H is None:
            return {"status": self.status}
        det = float(np.linalg.det(self.H))
        cond = float(np.linalg.cond(self.H)) if self._is_usable() else None
        return {
            "status": self.status,
            "reason": self.reason,
            "determinant": round(det, 10),
            "condition_number": (round(cond, 3) if cond is not None and np.isfinite(cond)
                                 else None),
        }

    # ---------------------------------------------------------- mappings
    def map_points(self, points: Any, inverse: bool = False) -> np.ndarray:
        """Map (N,2) points through the homography. Raises ValueError if invalid.

        ``inverse=False``: from_frame -> to_frame (default rectified->original
        uses the stored forward matrix H_rectified_to_original; callers pass
        ``inverse=True`` to go the other way).
        """
        if not self.is_valid:
            raise ValueError(
                f"coordinate mapping refused: transform status='{self.status}'"
                + (f" ({self.reason})" if self.reason else ""))
        pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
        H = self.H if not inverse else np.linalg.inv(self.H)
        mapped = cv2.perspectiveTransform(pts.reshape(-1, 1, 2), H).reshape(-1, 2)
        if not np.all(np.isfinite(mapped)):
            raise ValueError("coordinate mapping produced non-finite output — "
                             "transformation not trustworthy for these points")
        return mapped

    def map_polygon(self, points: Any, inverse: bool = False,
                    decimals: int = 2) -> list[list[float]]:
        """Map a polygon and return a JSON-safe list of [x, y] pairs."""
        mapped = self.map_points(points, inverse=inverse)
        return [[round(float(x), decimals), round(float(y), decimals)] for x, y in mapped]

    def roundtrip_error_px(self, points: Any) -> float:
        """Max numerical round-trip error (forward then inverse).

        This is a NUMERICAL CONSISTENCY check of the matrix pair — it is NOT a
        statement of geometric accuracy against ground truth.
        """
        pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
        forward = self.map_points(pts, inverse=False)
        back = self.map_points(forward, inverse=True)
        return round(float(np.linalg.norm(back - pts, axis=1).max()), 6)

    def to_dict(self) -> dict:
        return {
            "from_frame": self.from_frame,
            "to_frame": self.to_frame,
            "status": self.status,
            "reason": self.reason,
            "matrix": matrix_to_lists(self.H),
            "diagnostics": self.diagnostics(),
        }


def translation_record(bbox: list[int], offset: tuple[int, int],
                       frame_from: str, frame_to: str) -> dict:
    """Record a pure-translation step between adjacent frames.

    ``bbox`` is [x, y, w, h] in ``frame_from``; ``offset`` is (dx, dy) added to
    move into ``frame_to``. Returns the translated bbox plus an explicit,
    auditable description of the translation.
    """
    x, y, w, h = bbox
    dx, dy = int(offset[0]), int(offset[1])
    return {
        "bbox": [x + dx, y + dy, w, h],
        "offset": [dx, dy],
        "from_frame": frame_from,
        "to_frame": frame_to,
        "method": "translation (recorded offset)",
    }


def component_coordinate_record(bbox_crop: list[int],
                                crop_offset: tuple[int, int],
                                cell_bbox_rectified: list[int] | None,
                                transform: CoordinateTransform | None = None) -> dict:
    """Full 4-frame coordinate block for one detected structure component.

    ``bbox_crop``: [x, y, w, h] of the component in CROP-local coordinates
    (as produced by the structure detector on the cropped interior patch).

    Restores, in order:
    1. CROP -> CELL      : add the recorded interior-crop offset.
    2. CELL -> RECTIFIED : add the cell bbox origin within the rectified image.
    3. RECTIFIED -> ORIGINAL : perspective map through ``transform`` — only
       when the transform is VALID; otherwise the polygon is ``None`` and the
       status says so (never a fake mapping).

    ``coordinate_status``:
    - ``full_chain``        : all four frames resolved.
    - ``crop_cell_rectified``: chain valid up to RECTIFIED (no valid homography).
    - ``crop_only``         : even the rectified location is unknown.
    """
    x, y, w, h = (int(v) for v in bbox_crop)
    dx, dy = int(crop_offset[0]), int(crop_offset[1])
    record: dict[str, Any] = {
        "bbox_crop": [x, y, w, h],
        "frames": {
            FRAME_CROP: [x, y, w, h],
            FRAME_CELL: [x + dx, y + dy, w, h],
        },
        "coordinate_status": "crop_only",
    }
    if cell_bbox_rectified is None:
        return record
    cx0, cy0 = int(cell_bbox_rectified[0]), int(cell_bbox_rectified[1])
    rx, ry = cx0 + x + dx, cy0 + y + dy
    record["frames"][FRAME_RECTIFIED] = [rx, ry, w, h]
    record["coordinate_status"] = "crop_cell_rectified"
    if transform is not None and transform.is_valid:
        corners = np.array([[rx, ry], [rx + w, ry], [rx + w, ry + h], [rx, ry + h]],
                           dtype=np.float64)
        # transform.H maps ORIGINAL -> RECTIFIED; going back to the original
        # module frame therefore uses the INVERSE mapping (Workstream 2.4)
        record["frames"][FRAME_ORIGINAL] = {
            "polygon_xy": transform.map_polygon(corners, inverse=True),
            "method": "inverse homography (perspective)",
        }
        record["coordinate_status"] = "full_chain"
    else:
        record["frames"][FRAME_ORIGINAL] = {
            "polygon_xy": None,
            "method": None,
            "reason": ("transform invalid" if transform is not None and transform.status == INVALID
                       else "no valid rectification transform (unavailable)"),
        }
    return record
