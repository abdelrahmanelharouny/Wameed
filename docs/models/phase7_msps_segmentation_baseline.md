# Phase 7 — MSPS Binary Defect-Region Segmentation Baseline

**Code target:** main · **Baseline:** grayscale U-Net · **Data:** MSPS · **Empirical status:** pending local archive and real training.

## 1. Scope and task lock

Phase 7 implements one-class binary semantic segmentation using the expert masks supplied by MSPS. The foreground label is defect_region; this stage does not distinguish cracks, black spots, busbar breaks, or other defect types. It does not infer electrical isolation or power loss.

MSPS is reused because Phase 6 already selected it for an openly described binary-mask task. Reusing one verified source reduces dataset fragmentation and gives Wameed both a segmentation baseline and a box-derived detection baseline. PVEL-AD remains the future multi-class detection source after written access and license clearance. UCF-EL-Defect and BenchmarkELimages remain segmentation candidates only after license and schema audits.

## 2. Local dataset contract

Expected layout:

    data/raw/msps/
      train/
        images/
        masks/
      test/
        images/
        masks/

Each image must have exactly one mask with the same case-insensitive filename stem. Supported suffixes are PNG, JPEG, TIFF, and BMP. Image and mask dimensions must match before resizing. The loader records SHA-256 hashes, dimensions, and mask foreground counts. It never rewrites the source files.

The official partition is preserved: 1,000 train-pool pairs and 500 held-out test pairs. A deterministic, image-level mask-presence-stratified validation subset is carved from official train only. The dataset description does not expose module or capture-sequence identifiers; no group-disjoint or unseen-module claim is made.

## 3. Model and preprocessing

- Input: grayscale image, scaled to [0, 1].
- Model input: square 320×320 by default; image resize uses bilinear interpolation.
- Mask resize: nearest-neighbor only; masks are binarized by non-zero foreground.
- Architecture: U-Net trained from random initialization, one input channel and one output logit channel.
- Normalization: GroupNorm, so small batches do not depend on running BatchNorm statistics.
- Loss: BCE-with-logits + per-image soft Dice loss.
- Default augmentation: none. Any augmentation requires a documented physical-validity decision.

## 4. Selection, test discipline and metrics

Checkpoint selection uses macro-image Dice on validation at threshold 0.5. After the checkpoint is frozen, the segmentation threshold is selected on validation only by macro-image Dice. The official test partition is then evaluated once with the frozen checkpoint and threshold.

Metrics include global pixel Dice/IoU, precision, recall, specificity, pixel accuracy, macro-image Dice and macro-image IoU. Reports include the selected threshold, validation curve, held-out metrics, training history, split-manifest hash, checkpoint, and prediction masks resized back to source dimensions.

## 5. Reproducibility and artifact policy

    pip install -e ".[imaging,segmentation,dev]"
    python scripts/train_phase7_msps.py --device auto

Defaults are 20 epochs, batch size 4, image size 320, seed 42, and AdamW. A GPU is recommended; CPU is supported but may be slow. Each run receives a unique directory under model_artifacts/phase7/msps/. Raw datasets, local split manifests, checkpoints, predictions, and Model Cards stay outside Git and are covered by .gitignore.

## 6. Acceptance boundary

The adapter, U-Net, training protocol, threshold selection, metrics, artifact writer, CLI and synthetic regression tests are software deliverables. CI success proves software contracts only. Phase 7 scientific acceptance still requires downloading the MSPS archive, verifying the source release and license, checking the official 1,000/500 split, training, reviewing held-out masks and errors, and recording domain review. No Dice/IoU score or generalization claim is asserted until that run occurs.
