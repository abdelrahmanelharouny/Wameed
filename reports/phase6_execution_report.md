# Phase 6 — MSPS Defect-Region Detection Execution Report

**Code location:** main  
**Implementation status:** detector baseline and synthetic contract coverage implemented  
**Scientific status:** BLOCKED pending the local MSPS archive, real training and review

## Delivered

- MSPS image/mask folder adapter with stem pairing, dimension validation, exact source SHA-256 records and fail-closed checks for missing/ambiguous files.
- 8-connected-component conversion from binary expert masks to XYXY boxes.
- One-class Faster R-CNN ResNet-50 FPN model initialized from scratch, with small anchors and no pretrained weight download.
- Official train/test split preservation; positive/negative image-level validation holdout carved only from the official training pool.
- Validation-only checkpoint selection by AP50 with AP50:95 tie-break.
- AP50, AP50:95, precision, recall and F1 evaluator using one-to-one IoU matching.
- Experiment record, split manifest, training history, test predictions and Model Card output under ignored model artifacts.
- Synthetic tests for mask conversion, image/mask pairing, input integrity, detection metrics and model construction.

## Critical limits

MSPS publishes binary segmentation masks, not native object instances or fine-grained defect classes. The Phase 6 target is one class, defect_region, with boxes derived from connected mask components. This is not a recreation of PVEL-AD's 12-class detector.

The public dataset description does not expose module/capture-sequence identifiers. The internal validation split is image-level and is not group-disjoint. No unseen-module or cross-camera generalization is claimed.

## Real-data execution

The MSPS archive is not committed to Git and was not available in the execution workspace. Thus no model was trained on MSPS in this execution, no AP values are claimed, and Phase 6 scientific acceptance remains open. Download the Zenodo archive, organize paired image/mask directories as documented in `docs/models/phase6_msps_detection_baseline.md`, train, and review the held-out results before closure.
