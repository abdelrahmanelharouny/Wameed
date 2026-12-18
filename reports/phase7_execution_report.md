# Phase 7 — Software Execution Report

**Code location:** main · **Implementation:** delivered · **Scientific acceptance:** pending MSPS archive and domain review.

## Delivered software

1. Strict MSPS image/mask adapter with exact stem pairing, dimension checks, SHA-256 provenance and binary-mask semantics.
2. Grayscale U-Net trained from random initialization with GroupNorm.
3. BCE-with-logits + soft Dice loss.
4. Deterministic mask-presence-stratified validation split carved only from the official training pool.
5. Validation-only checkpoint selection and segmentation-threshold selection.
6. Global pixel and macro-image Dice/IoU, precision, recall, specificity and pixel accuracy.
7. Held-out test prediction masks, split manifest, training history, metrics, experiment record and Model Card.
8. CLI at scripts/train_phase7_msps.py.
9. Synthetic tests for metrics, threshold provenance, strict sample pairing, dimensions and U-Net forward/loss behavior.

## Dataset boundary

MSPS is shared with Phase 6. Its binary masks support both derived one-class detection boxes and pixel-level binary segmentation. No new dataset is required for the Phase 7 baseline. Multi-class segmentation using UCF-EL-Defect or BenchmarkELimages remains deferred until source version, annotations, license, and split policy are approved.

## Real-data boundary

The archive is not included in Git and no real model has been trained in this code change. No empirical Dice/IoU is claimed. Scientific acceptance requires a real local archive, integrity and annotation audit, training, held-out review, and PV-domain sign-off.
