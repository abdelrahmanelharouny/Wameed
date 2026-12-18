# Phase 6 — MSPS Binary Defect-Region Detection Baseline

**Implementation:** Phase 6.0.0 on main  
**Data source:** MSPS, DOI 10.5281/zenodo.21549573  
**Empirical status:** implementation and synthetic contract tests; real-data training is pending the local archive.

## 1. Dataset decision and exact task

MSPS contains 1,500 production-line electroluminescence crops at 640×590 pixels. Its published split contains 1,000 training images and 500 test images. The repository describes binary expert segmentation masks, with representative defects including busbar breaks, black spots and cracks. The masks were independently annotated by two PV-domain experts, with disagreements reviewed by a third expert. The dataset repository declares CC BY 4.0. Cite the DOI and accompanying DACN manuscript when using the data.

MSPS does not provide the 12 semantic defect classes or native instance boxes used by PVEL-AD. Phase 6 therefore freezes a narrower task:

- Foreground class: defect_region.
- Input: one EL image crop.
- Target: XYXY boxes derived from 8-connected components in the binary expert mask.
- Background: implicit class 0; defect_region: class 1.

These are derived region boxes, not original instance annotations. A disconnected physical defect may become multiple targets, while touching regions may merge. Results must not be described as crack-vs-corrosion or any other multi-class defect recognition.

PVEL-AD remains a future source for fine-grained multi-class detection after its access and license terms are formally cleared. A public download URL alone does not waive the repository's signed institutional request instructions.

## 2. Local data layout

Download the official MSPS archive from the Zenodo record and extract it locally. Do not commit raw images, masks, or derived predictions. Arrange or point the CLI at paired image and mask folders with identical file stems:

```text
data/raw/msps/
  train/
    images/
      sample_001.png
    masks/
      sample_001.png
  test/
    images/
    masks/
```

The source release describes 1,000 official training items and 500 official test items. The adapter recursively scans the supplied folders, pairs files by case-insensitive stem, rejects ambiguous or unmatched pairs, checks image/mask dimensions, and hashes each source file. It accepts PNG/JPEG/TIFF/BMP images. The mask is interpreted as binary: zero is background and any non-zero pixel is foreground.

If the extracted archive uses a different folder layout, pass the actual folders with the CLI arguments; do not rename or alter mask pixels to force a match. Confirm the pairing against the source archive before training.

## 3. Annotation conversion and model

The loader converts every 8-connected foreground component into a box using the component's exact pixel bounds. The default minimum component area is one pixel so that tiny annotated targets are not silently filtered. Any change to this value is a dataset/annotation decision and must be recorded.

The baseline is Faster R-CNN with a ResNet-50 FPN backbone, exactly one foreground class, random initialization, and no downloaded pretrained weights. A multi-scale anchor generator includes small anchors for the tiny defect regions described by the dataset authors. The train command uses SGD, deterministic seeds, and a fixed validation-only checkpoint selection policy.

The official 500-image test partition remains untouched during model selection. A deterministic 15% positive/negative image-level validation subset is carved from the official training pool. The public dataset description does not provide module or capture-sequence group identifiers, so this split is not group-disjoint; correlated two-cell crops may cross partitions. No unseen-module generalization claim is allowed.

## 4. Metrics and outputs

Metrics include:

- AP50 and AP50:95 (IoU 0.50 through 0.95, step 0.05).
- Precision, recall and F1 at score threshold 0.50 and IoU 0.50.
- Number of images, positive images and ground-truth component boxes.

Outputs are written under ignored `model_artifacts/phase6/msps/`:

- `best_model.pth` — validation-selected checkpoint.
- `split_manifest.json` — sample IDs, image/mask hashes and partition policy.
- `validation_metrics.json`, `training_history.json`.
- `test_metrics` inside `experiment_record.json`.
- `test_predictions.json` and `MODEL_CARD.md`.

No training weights or dataset pixels are committed to Git.

## 5. Execute

Install the optional dependencies:

```bash
pip install -e ".[imaging,detection,dev]"
python scripts/train_phase6_msps.py --device auto
```

For explicit source folders:

```bash
python scripts/train_phase6_msps.py \
  --train-images data/raw/msps/train/images \
  --train-masks data/raw/msps/train/masks \
  --test-images data/raw/msps/test/images \
  --test-masks data/raw/msps/test/masks \
  --epochs 12 --batch-size 2 --seed 42
```

Start with a modest epoch count and inspect the full loss/validation history. Real training may be slow on CPU; a GPU is recommended for the 640-pixel crops. The official held-out test is evaluated once after the validation checkpoint is frozen.

## 6. Acceptance boundary

The code, data adapter, box derivation, metrics and synthetic regression tests are implemented. The actual MSPS archive is not stored in this repository or present in the assisted execution workspace. Therefore no real Faster R-CNN checkpoint, AP score, latency claim or scientific acceptance is asserted here.

Before declaring Phase 6 scientifically accepted, the MSPS archive must be downloaded and verified against the DOI, sample counts and license; image/mask pairing must be audited; training must complete; held-out errors and predictions must be reviewed by a PV-domain reviewer; and limitations from the missing source-group identifiers must be accepted explicitly.
