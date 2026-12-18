# Phase 8 — Defect Geometry Metrics

**Software baseline:** implemented on main · **Physical calibration:** optional, must be supplied as a traceable calibration record · **Scientific acceptance:** requires expert/manual reference comparison.

## Scope

Phase 8 converts a binary defect-region segmentation mask into geometric measurements. It consumes a mask from Phase 7 or a reviewed annotation. It does not infer electrical disconnection and does not turn dark-pixel ratio into power loss.

## Outputs

- Defect-region area in pixels and fraction of the input image.
- 4-connected pixel-edge perimeter.
- 8-neighbour skeleton graph length.
- Connected-component count and per-component area, bounding box and centroid.
- Overall bounding box and centroid in pixel-centre coordinates.
- Optional area, perimeter, skeleton length and centroid in physical units.

Physical measurements are omitted unless both horizontal and vertical mm-per-pixel scales, a calibration ID and a calibration source are supplied. Anisotropic pixel scales are supported. Area uncertainty is propagated from the supplied x/y scale uncertainties. The caller is responsible for ensuring that the calibration applies to the exact image plane and acquisition setup.

## Coordinate and semantic rules

Bounding boxes use [x_min, y_min, x_max_exclusive, y_max_exclusive]. Centroids use pixel-centre coordinates. The mask is interpreted as a segmented visual defect region; its area must not be labelled inactive electrical area. Geometry is not a power-loss estimate.

## CLI

    python scripts/analyze_mask_geometry.py path/to/defect_mask.png
    python scripts/analyze_mask_geometry.py path/to/defect_mask.png       --mm-per-pixel-x 0.025 --mm-per-pixel-y 0.025       --calibration-id camera-checkerboard-2026-01       --calibration-source calibration-record.json

The command writes JSON to stdout or to the optional --output path. Synthetic tests cover pixel-only and calibrated measurements, anisotropic scales, uncertainty, empty masks and invalid inputs.

## Acceptance boundary

The software provides deterministic measurements and a traceable physical-scale contract. The manual-reference agreement study and real pixel-to-mm calibration remain empirical gates. No real-data metric agreement or production measurement claim is made by CI.
