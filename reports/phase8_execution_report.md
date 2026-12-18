# Phase 8 — Geometry Metrics Execution Report

**Code location:** main · **Software implementation:** delivered · **Empirical acceptance:** pending calibrated reference masks and manual measurements.

## Delivered

- Binary-mask area, image-area fraction, exposed-edge perimeter, skeleton length, connected components, per-component boxes and centroids.
- Pixel-centre coordinate convention and exclusive maximum bbox coordinates.
- Optional anisotropic pixel-to-mm conversion tied to calibration ID/source.
- Propagation of supplied x/y pixel-scale uncertainty to mm² area uncertainty.
- CLI and versioned JSON schema.
- Synthetic tests for rectangles, disconnected components, empty masks, physical scaling and invalid calibration.

## Scientific boundary

The output represents the geometry of a segmented visual defect region. It is not an electrical inactive-area measurement. Physical units are withheld unless a calibration record is explicitly supplied. Manual-reference agreement and calibration validity still require real reference data and review.
