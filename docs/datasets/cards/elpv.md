# Dataset Card — ELPV (elpv)

| Field | Value |
| --- | --- |
| Registry ID | `elpv` |
| Source | https://github.com/zae-bayern/elpv-dataset |
| Distribution | Official `elpv-dataset` PyPI wheel; licensed images are excluded from Git |
| License | **Images: CC BY-NC-SA 4.0** (non-commercial; commercial use requires owner permission). Code: Apache-2.0 |
| Local audit | 2,624 images, 300×300 grayscale; 44 modules at source level; local audit recorded 0 corrupt images and 0 exact duplicates |

## Content and native annotations

- 2,624 EL cell images, originally captured from mono and poly modules.
- `labels.csv` contains `defect_probability` and `module_type` (`mono` / `poly`).
- Ordered severity proxy values: `0`, `1/3`, `2/3`, `1`. Middle values may appear as `0.33` / `0.67` or repeating-third float encodings.
- Audited distribution: 0.0 → 1,508; 1/3 → 295; 2/3 → 106; 1.0 → 715. Module type: mono 1,074 / poly 1,550.
- The adapter preserves the native float and accepts equivalent middle-bin representations within absolute tolerance 0.005.

## Wameed role

Phase 5 classical HOG+SVM and one grayscale ResNet-18 baseline for **cell-level severity classification**. ELPV does not provide physical defect-type labels. Do not map its severity values to Layer B crack, finger, busbar, corrosion, or electrical-isolation classes.

## Limitations and license

ELPV has no per-image module identifier, so module-level disjoint partitions cannot be proven. The current split is near-duplicate-group disjoint, not a cross-module split. Related/derived datasets such as Solar-Cell-Segmentation are not independent external test sources. Image licensing is non-commercial; commercial use and trained-weight distribution require a separate rights review.

## Phase 5 audit interpretation

The expected `unexpected_probability_values` list is empty after tolerant parsing of the four documented severity levels. This is a label-representation correction, not a change to class counts or a relabeling of source data. Models, predictions and licensed-derived artifacts remain local and are not committed.
